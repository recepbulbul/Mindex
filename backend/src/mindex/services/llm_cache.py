"""Persistent LLM response cache (F3, NF5): an identical request is answered from the
`llm_responses` table instead of the server.

`temperature: 0` and a fixed `seed` do not make llama-server's answer to one request perfectly
stable across server states (#72: a run killed mid-day and resumed could get another answer to
the very request it had already sent). So reproducibility must not depend on asking again: the
first answer to a request is the answer.

The key is the SHA-256 of the canonical JSON of the request body actually sent (`cache_key`).
Lookup and store each run in their own short session, never in the caller's: an answer is
committed as soon as the server gave it, so it survives the rollback of an interrupted day and
the resumed day replays it. Only answers are stored; `LLMUnavailableError` (and any other
error) passes through and leaves no row.

The cache is shared by all experiments: the model is identified by its name in the request, so
after swapping the model file under the same name the table must be emptied.
"""

import hashlib
import json
from collections.abc import Callable, Mapping
from typing import Any, Protocol

from opentelemetry.util.types import AttributeValue
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from mindex import telemetry
from mindex.db.models import LlmResponse


class RequestClient(Protocol):
    """A chat client that separates building the request from sending it (`LlamaCppClient`)."""

    def request_body(
        self, messages: list[dict[str, str]], *, schema: Mapping[str, Any]
    ) -> dict[str, Any]: ...

    def send(self, body: Mapping[str, Any]) -> tuple[str, dict[str, AttributeValue]]: ...


def cache_key(body: Mapping[str, Any]) -> str:
    """SHA-256 (hex) of the body's canonical JSON: sorted keys, compact separators, UTF-8."""
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class CachedChatClient:
    """A `ChatClient` that asks `inner` only for requests `llm_responses` does not hold.

    `sessions` must open sessions that commit on their own (in production: a connection of
    their own), independent of the transaction the caller is in.
    """

    def __init__(self, inner: RequestClient, sessions: Callable[[], Session]) -> None:
        self.inner = inner
        self.sessions = sessions

    def complete(self, messages: list[dict[str, str]], *, schema: Mapping[str, Any]) -> str:
        body = self.inner.request_body(messages, schema=schema)
        key = cache_key(body)
        stored = select(LlmResponse.content).where(LlmResponse.key == key)
        with self.sessions() as session:
            cached = session.scalar(stored)
        if cached is not None:
            telemetry.annotate({telemetry.MODEL: str(body["model"]), telemetry.CACHE_HIT: True})
            return cached
        content, usage = self.inner.send(body)
        telemetry.annotate({telemetry.CACHE_HIT: False})
        with self.sessions() as session:
            session.execute(
                insert(LlmResponse)
                .values(
                    key=key,
                    model=str(body["model"]),
                    content=content,
                    prompt_tokens=usage.get(telemetry.INPUT_TOKENS),
                    completion_tokens=usage.get(telemetry.OUTPUT_TOKENS),
                )
                .on_conflict_do_nothing()
            )
            session.commit()
            # A concurrent writer of the same key may have won: its answer is the stored one.
            return session.scalar(stored) or content
