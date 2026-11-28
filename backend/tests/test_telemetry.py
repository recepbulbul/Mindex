"""Tracing (NF4): a strict no-op without Langfuse keys; with a provider, one trace per decision
whose spans carry the agent, day number, prompt version, attempt, outcome, model and tokens,
and never a real symbol or a calendar date."""

import io
import json
import urllib.request
from collections.abc import Sequence
from typing import Any

import httpx2
import pytest
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http import trace_exporter
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import SecretStr

from conftest import trace_hex
from mindex import telemetry
from mindex.agents.llm import DECISION_V2, LlamaCppClient, LLMAgent, LLMUnavailableError
from mindex.config import Settings
from mindex.db.models import EMBEDDING_DIM
from mindex.logging_config import add_trace_ids
from mindex.memory.embedder import EmbeddingUnavailableError, LlamaServerEmbedder
from mindex.postmortem.lesson import POSTMORTEM_PROMPT_VERSION, write_lesson
from mindex.sim.market import MarketData
from test_agents import GOOD, FakeChat, obs
from test_postmortem import ASSETS, CF, FakeClient, reply


def named(spans: InMemorySpanExporter, name: str) -> list[ReadableSpan]:
    return [s for s in spans.get_finished_spans() if s.name == name]


def attrs(span: ReadableSpan) -> dict[str, Any]:
    return dict(span.attributes or {})


def settings(**langfuse: Any) -> Settings:
    return Settings(_env_file=None, **langfuse)  # pyright: ignore[reportCallIssue]


# --- off by default ---------------------------------------------------------


def test_without_keys_tracing_is_a_no_op(market: MarketData) -> None:
    for partial in (
        {},
        {"langfuse_host": "http://localhost:3000"},  # what .env.example ships: host, no keys
        {"langfuse_host": "http://localhost:3000", "langfuse_public_key": "pk"},
        {"langfuse_public_key": "pk", "langfuse_secret_key": SecretStr("sk")},
    ):
        assert telemetry.configure_tracing(settings(**partial)) is False
    with telemetry.span("llm.call", attempt=1) as current:
        assert not current.is_recording()
        assert telemetry.trace_id(current) is None
        assert add_trace_ids(None, "info", {"event": "x"}) == {"event": "x"}
    agent = LLMAgent(FakeChat([GOOD]))
    assert agent.decide(obs(market, 40)) is not None
    assert agent.last_trace_id is None


def test_tracing_does_not_change_decisions(market: MarketData, spans: InMemorySpanExporter) -> None:
    traced = LLMAgent(FakeChat(["not json", GOOD])).decide(obs(market, 40))
    telemetry.set_provider(None)
    plain = LLMAgent(FakeChat(["not json", GOOD])).decide(obs(market, 40))
    assert traced == plain
    assert traced is not None


# --- decisions --------------------------------------------------------------


def test_a_decision_is_one_trace_with_a_span_per_attempt(
    market: MarketData, spans: InMemorySpanExporter
) -> None:
    agent = LLMAgent(FakeChat(["not json", GOOD]), prompt_version=DECISION_V2)
    with telemetry.scope(experiment="exp-1"):
        agent.decide(obs(market, 40, step=9))

    (decision,) = named(spans, "llm.decision")
    first, second = named(spans, "llm.call")
    assert agent.last_trace_id == trace_hex(decision)
    assert {trace_hex(first), trace_hex(second)} == {agent.last_trace_id}
    assert first.parent is not None
    assert trace_hex(first) == trace_hex(decision)
    common = {
        "mindex.experiment": "exp-1",
        telemetry.SESSION: "exp-1",
        "mindex.agent": "llm-momentum",
        "mindex.day": 9,
        "mindex.prompt_version": DECISION_V2,
    }
    assert attrs(decision) == {**common, "mindex.attempts": 2, telemetry.OUTCOME: "ok"}
    assert (
        attrs(first).items()
        >= {
            **common,
            "mindex.attempt": 1,
            telemetry.OUTCOME: "invalid_json",
            telemetry.OBSERVATION_TYPE: "generation",
            telemetry.OBSERVATION_OUTPUT: "not json",
        }.items()
    )
    assert attrs(second)["mindex.attempt"] == 2
    assert attrs(second)[telemetry.OUTCOME] == "ok"
    assert second.end_time is not None
    assert second.start_time is not None
    assert second.end_time >= second.start_time  # the span's duration is the latency
    # Exactly what the model saw and said: codes and day numbers, no symbol, no date.
    exported = json.dumps([attrs(s) for s in spans.get_finished_spans()], ensure_ascii=False)
    assert "ASSET_A" in exported
    for leak in ("BTC", "ETH", "2025"):
        assert leak not in exported


def test_a_held_position_and_an_unreachable_server_are_outcomes(
    market: MarketData, spans: InMemorySpanExporter
) -> None:
    LLMAgent(FakeChat(["{}"]), max_retries=1).decide(obs(market, 40))
    (held,) = named(spans, "llm.decision")
    assert attrs(held)[telemetry.OUTCOME] == "held"
    assert [attrs(s)[telemetry.OUTCOME] for s in named(spans, "llm.call")] == [
        "schema_violation",
        "schema_violation",
    ]

    spans.clear()
    with pytest.raises(LLMUnavailableError):
        LLMAgent(FakeChat([LLMUnavailableError("connection refused")])).decide(obs(market, 40))
    for span in spans.get_finished_spans():
        assert attrs(span)[telemetry.OUTCOME] == "LLMUnavailableError"


# --- HTTP clients -----------------------------------------------------------


def test_llama_client_reports_model_and_tokens(
    monkeypatch: pytest.MonkeyPatch, spans: InMemorySpanExporter
) -> None:
    payloads = [
        {
            "choices": [{"message": {"content": "{}"}}],
            "usage": {"prompt_tokens": 812, "completion_tokens": 64, "total_tokens": 876},
        },
        {"choices": [{"message": {"content": "{}"}}]},  # a server that sends no usage
        {"choices": [{"message": {"content": "{}"}}]},
    ]

    def urlopen(_req: object, timeout: float) -> io.BytesIO:
        return io.BytesIO(json.dumps(payloads.pop(0)).encode())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    client = LlamaCppClient("http://llm/v1", "qwen-test")
    for _ in range(2):
        with telemetry.span("llm.call"):
            assert client.complete([{"role": "user", "content": "hi"}], schema={}) == "{}"
    assert client.complete([{"role": "user", "content": "hi"}], schema={}) == "{}"  # no span

    with_usage, without = named(spans, "llm.call")
    assert attrs(with_usage) == {
        telemetry.MODEL: "qwen-test",
        telemetry.INPUT_TOKENS: 812,
        telemetry.OUTPUT_TOKENS: 64,
    }
    assert attrs(without) == {telemetry.MODEL: "qwen-test"}


def test_embedding_calls_are_traced(spans: InMemorySpanExporter) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if b"down" in request.content:
            raise httpx2.ConnectError("refused", request=request)
        vector = [1.0] + [0.0] * (EMBEDDING_DIM - 1)
        return httpx2.Response(
            200,
            json={"data": [{"index": 0, "embedding": vector}], "usage": {"prompt_tokens": 7}},
        )

    client = LlamaServerEmbedder(
        "http://emb/v1", "emb-test", transport=httpx2.MockTransport(handler)
    )
    with telemetry.span("llm.decision", agent="llm-momentum", day=3):
        client.embed(["ASSET_A dersi"])
    with pytest.raises(EmbeddingUnavailableError):
        client.embed(["down"])

    ok, failed = named(spans, "embedding")
    assert attrs(ok) == {
        "mindex.agent": "llm-momentum",  # inherited from the decision it belongs to
        "mindex.day": 3,
        "mindex.inputs": 1,
        telemetry.OBSERVATION_TYPE: "embedding",
        telemetry.MODEL: "emb-test",
        telemetry.INPUT_TOKENS: 7,
        telemetry.OUTCOME: "ok",
    }
    assert ok.parent is not None
    assert attrs(failed)[telemetry.OUTCOME] == "EmbeddingUnavailableError"
    assert "dersi" not in json.dumps(attrs(ok))  # the texts themselves are not exported


# --- post-mortem ------------------------------------------------------------


def test_lesson_attempts_are_traced(spans: InMemorySpanExporter) -> None:
    client = FakeClient(LLMUnavailableError("timeout"), "not json", reply(outcome="gain"), reply())
    assert write_lesson(client, CF, assets=ASSETS, max_retries=3).accepted
    calls = named(spans, "llm.call")
    assert [attrs(s)[telemetry.OUTCOME] for s in calls] == [
        "LLMUnavailableError",
        "invalid_lesson",
        "inconsistent",
        "ok",
    ]
    assert [attrs(s)["mindex.attempt"] for s in calls] == [1, 2, 3, 4]
    assert all(attrs(s)["mindex.prompt_version"] == POSTMORTEM_PROMPT_VERSION for s in calls)
    exported = json.dumps([attrs(s) for s in calls], ensure_ascii=False)
    assert "ASSET_B" in exported
    for leak in ("ETH", "BTC", "2025", "03-05"):
        assert leak not in exported


# --- Langfuse export and logs -----------------------------------------------


class FakeOtlpExporter(InMemorySpanExporter):
    created: Sequence["FakeOtlpExporter"] = ()

    def __init__(self, endpoint: str, headers: dict[str, str]) -> None:
        super().__init__()
        self.endpoint = endpoint
        self.headers = headers
        FakeOtlpExporter.created = (*FakeOtlpExporter.created, self)


def test_with_keys_spans_go_to_langfuse_otlp_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(trace_exporter, "OTLPSpanExporter", FakeOtlpExporter)
    configured = settings(
        langfuse_host="http://langfuse.test:3000/",
        langfuse_public_key="pk-lf-test",
        langfuse_secret_key=SecretStr("sk-lf-test"),
    )
    try:
        assert telemetry.configure_tracing(configured) is True
        assert telemetry.configure_tracing(configured) is True  # idempotent: one exporter
        (exporter,) = FakeOtlpExporter.created
        assert exporter.endpoint == "http://langfuse.test:3000/api/public/otel/v1/traces"
        # Basic base64("pk-lf-test:sk-lf-test")
        assert exporter.headers == {"Authorization": "Basic cGstbGYtdGVzdDpzay1sZi10ZXN0"}
        with telemetry.span("llm.decision") as current:
            assert current.is_recording()
            line = add_trace_ids(None, "info", {"event": "llm_decision"})
            assert line["trace_id"] == telemetry.trace_id(current)
            assert len(line["span_id"]) == 16
        assert not trace.get_current_span().is_recording()
    finally:
        telemetry.set_provider(None)
