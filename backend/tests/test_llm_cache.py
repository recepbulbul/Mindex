# Fixtures are imported from test_runner, so parameters of the same name redefine them.
# ruff: noqa: F811
"""LLM response cache (F3, NF5): the key, the client wrapper and, at the runner, a server that
never gives the same answer twice: with the cache a repeated run and a killed-and-resumed run
are bit for bit the uninterrupted one; without it the resumed run differs."""

import json
import uuid
from collections.abc import Callable, Iterator, Mapping
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.util.types import AttributeValue
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from mindex import telemetry
from mindex.agents.llm import ChatClient, LlamaCppClient, LLMAgent, LLMUnavailableError
from mindex.config import Settings
from mindex.db.models import (
    AgentRow,
    Experiment,
    ExperimentAgent,
    ExperimentStatus,
    LlmResponse,
    User,
    UserRole,
)
from mindex.domain.decision import FailureKind
from mindex.services.llm_cache import CachedChatClient, cache_key
from mindex.services.runner import ExperimentRunner, llama_cpp_clients
from mindex.sim.market import MarketData
from test_agents import GOOD, obs
from test_runner import (  # fixtures and helpers shared with the runner tests
    CONFIG,
    START,
    Crash,
    _record,  # pyright: ignore[reportPrivateUsage]
    sessions,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    settings,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    snapshot,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)

MESSAGES = [{"role": "system", "content": "s"}, {"role": "user", "content": '{"day":1}'}]
SCHEMA: dict[str, Any] = {"type": "object", "properties": {"a": {"type": "number"}}}

# ---------------------------------------------------------------- the key


def body(**over: Any) -> dict[str, Any]:
    client = LlamaCppClient("http://llm/v1", over.pop("model", "qwen"), seed=over.pop("seed", 7))
    return client.request_body(over.pop("messages", MESSAGES), schema=over.pop("schema", SCHEMA))


def test_key_is_the_sha256_of_the_canonical_body() -> None:
    key = cache_key(body())
    assert len(key) == 64
    assert key == cache_key(body())
    # Key order is not part of the request: neither at the top nor inside the schema.
    assert key == cache_key(dict(reversed(body().items())))
    assert key == cache_key(body(schema=dict(reversed(SCHEMA.items()))))
    # Canonical JSON is UTF-8, not \u escapes: the same text gives the same key either way.
    turkish = [{"role": "user", "content": "gün ışığı"}]
    assert cache_key(body(messages=turkish)) == cache_key(
        json.loads(json.dumps(body(messages=turkish)))
    )


@pytest.mark.parametrize(
    "changed",
    [
        {"model": "qwen-q8"},
        {"seed": 8},
        {"messages": [*MESSAGES[:1], {"role": "user", "content": '{"day":2}'}]},
        {"messages": MESSAGES[::-1]},  # the order of messages is part of the request
        {"schema": {**SCHEMA, "required": ["a"]}},
    ],
)
def test_key_changes_with_the_request(changed: dict[str, Any]) -> None:
    assert cache_key(body(**changed)) != cache_key(body())


def test_key_covers_every_field_of_the_request() -> None:
    for field in ("temperature", "response_format", "chat_template_kwargs"):
        assert cache_key({**body(), field: None}) != cache_key(body())


# ---------------------------------------------------------------- the client wrapper


class Server:
    """A llama-server that never repeats itself: its n-th answer depends on n. With `dies_at`
    the process running the experiment is killed while it waits for that answer."""

    def __init__(self, dies_at: int | None = None) -> None:
        self.answers = 0
        self.dies_at = dies_at

    def answer(self, request: Mapping[str, Any]) -> str:
        if self.answers + 1 == self.dies_at:
            raise Crash
        self.answers += 1
        n = self.answers
        user = json.loads(request["messages"][-1]["content"])
        allocations = [
            {"asset": code, "weight": round(0.05 + 0.05 * ((n + i) % 7), 2)}
            for i, code in enumerate(sorted(user.get("assets", {})))
        ]
        return json.dumps(
            {"allocations": allocations, "confidence": 0.5, "rationale": f"Sunucunun {n}. yanıtı."}
        )


class ServerClient:
    """`LlamaCppClient`'s request against a `Server` instead of HTTP."""

    def __init__(self, server: Server, model: str = "fake-model", seed: int = 0) -> None:
        self.server = server
        self.request_body = LlamaCppClient("http://llm/v1", model, seed=seed).request_body

    def send(self, body: Mapping[str, Any]) -> tuple[str, dict[str, AttributeValue]]:
        return self.server.answer(body), {telemetry.INPUT_TOKENS: 100, telemetry.OUTPUT_TOKENS: 9}

    def complete(self, messages: list[dict[str, str]], *, schema: Mapping[str, Any]) -> str:
        return self.send(self.request_body(messages, schema=schema))[0]


def rows(session: Session) -> list[LlmResponse]:
    session.expire_all()
    return list(session.scalars(select(LlmResponse)))


@pytest.mark.db
def test_a_repeated_request_is_answered_from_the_table(
    db_session: Session, sessions: Callable[[], Session]
) -> None:
    server = Server()
    client = CachedChatClient(ServerClient(server, "qwen", 7), sessions)
    first = client.complete(MESSAGES, schema=SCHEMA)
    assert client.complete(MESSAGES, schema=SCHEMA) == first
    assert (
        CachedChatClient(ServerClient(server, "qwen", 7), sessions).complete(
            MESSAGES, schema=SCHEMA
        )
        == first
    )  # another client (another agent, another run): the table is shared
    assert server.answers == 1
    (row,) = rows(db_session)
    assert (row.key, row.model, row.content) == (cache_key(body()), "qwen", first)
    assert (row.prompt_tokens, row.completion_tokens) == (100, 9)
    # Another seed is another request: the server is asked, and answers differently.
    other = CachedChatClient(ServerClient(server, "qwen", 8), sessions)
    assert other.complete(MESSAGES, schema=SCHEMA) != first
    assert server.answers == 2


@pytest.mark.db
def test_an_unreachable_server_leaves_no_row(
    db_session: Session, sessions: Callable[[], Session]
) -> None:
    class Down(ServerClient):
        def send(self, body: Mapping[str, Any]) -> tuple[str, dict[str, AttributeValue]]:
            raise LLMUnavailableError("connection refused")

    with pytest.raises(LLMUnavailableError):
        CachedChatClient(Down(Server()), sessions).complete(MESSAGES, schema=SCHEMA)
    assert rows(db_session) == []
    # ... so the request is asked again once the server is back.
    assert CachedChatClient(ServerClient(Server()), sessions).complete(MESSAGES, schema=SCHEMA)


@pytest.mark.db
def test_a_concurrent_writer_of_the_same_key_wins_without_an_error(
    db_session: Session, sessions: Callable[[], Session]
) -> None:
    class Raced(ServerClient):
        """Another worker stores its answer to the same request while this one waits."""

        def send(self, body: Mapping[str, Any]) -> tuple[str, dict[str, AttributeValue]]:
            with sessions() as session:
                session.add(LlmResponse(key=cache_key(body), model="fake-model", content="first"))
                session.commit()
            return "second", {}

    client = CachedChatClient(Raced(Server()), sessions)
    assert client.complete(MESSAGES, schema=SCHEMA) == "first"  # what every later call gets
    assert [r.content for r in rows(db_session)] == ["first"]


@pytest.mark.db
def test_retries_resend_the_request_and_get_the_cached_answer(
    market: MarketData, sessions: Callable[[], Session]
) -> None:
    """A decision's retries are byte-identical requests, so with the cache they replay the
    first (invalid) answer: three attempts and their failures are recorded as before, the
    server is asked once."""

    class FirstBad(ServerClient):
        def __init__(self) -> None:
            super().__init__(Server())
            self.bodies: list[str] = []

        def send(self, body: Mapping[str, Any]) -> tuple[str, dict[str, AttributeValue]]:
            self.bodies.append(json.dumps(body))
            return ("not json" if len(self.bodies) == 1 else GOOD), {}

    plain = FirstBad()
    agent = LLMAgent(plain, max_retries=2)
    assert agent.decide(obs(market, 40)) is not None  # no cache: the second answer is taken
    assert len(plain.bodies) == 2
    assert plain.bodies[0] == plain.bodies[1]

    inner = FirstBad()
    agent = LLMAgent(CachedChatClient(inner, sessions), max_retries=2)
    assert agent.decide(obs(market, 40)) is None
    assert agent.stats.attempts == [3]
    assert agent.last_failures == (FailureKind.INVALID_JSON,) * 3
    assert len(inner.bodies) == 1


@pytest.mark.db
def test_the_call_span_says_whether_the_cache_answered(
    sessions: Callable[[], Session], spans: InMemorySpanExporter
) -> None:
    client = CachedChatClient(ServerClient(Server(), "qwen"), sessions)
    for _ in range(2):
        with telemetry.span("llm.call"):
            client.complete(MESSAGES, schema=SCHEMA)
    miss, hit = (dict(s.attributes or {}) for s in spans.get_finished_spans())
    assert miss == {telemetry.CACHE_HIT: False}  # model and tokens: `LlamaCppClient.send`
    assert hit == {telemetry.CACHE_HIT: True, telemetry.MODEL: "qwen"}  # no tokens were spent


def test_the_setting_switches_the_production_client(settings: Settings) -> None:
    sessions = sessionmaker()  # never opened: no request is made
    exp = Experiment(model_version="qwen-test", seed=3)
    assert settings.llm_response_cache  # on by default
    cached = llama_cpp_clients(settings, sessions)(exp)
    assert isinstance(cached, CachedChatClient)
    inner = cached.inner
    assert isinstance(inner, LlamaCppClient)
    assert (inner.model, inner.seed) == ("qwen-test", 3)
    off = settings.model_copy(update={"llm_response_cache": False})
    plain = llama_cpp_clients(off, sessions)(exp)
    assert isinstance(plain, LlamaCppClient)  # exactly the client of before the cache
    assert (plain.model, plain.seed, plain.url) == (inner.model, inner.seed, inner.url)


# ---------------------------------------------------------------- the runner

DAYS = 10
LLM_AGENTS = 2
KILLED_AT = 5 * LLM_AGENTS + 2  # day 5: the first LLM agent has its answer, the second waits
ClientFactory = Callable[[Experiment], ChatClient]


class Lab:
    """Committed rows on real connections, as in production: the cache's own transaction must
    survive the rollback of the day's (the shared-connection `sessions` fixture cannot show
    that: its commits are savepoints inside the day's transaction)."""

    def __init__(self, engine: Engine, settings: Settings) -> None:
        self.engine = engine
        self.settings = settings
        self.sessions = sessionmaker(engine, expire_on_commit=False)
        self.experiments: list[uuid.UUID] = []
        with self.sessions() as s:
            owner = User(email="onbellek@mindex.dev", password_hash="x", role=UserRole.RESEARCHER)
            s.add(owner)
            s.commit()
            self.owner_id = owner.id

    def experiment(self) -> uuid.UUID:
        slugs = ["equal-weight", "llm-momentum", "llm-risk-averse"]
        with self.sessions() as s:
            agents = {a.slug: a for a in s.scalars(select(AgentRow))}
            exp = Experiment(
                owner_id=self.owner_id,
                name="Önbellek",
                mode="replay",
                condition="C0",
                status=ExperimentStatus.QUEUED,
                start_date=START,
                end_date=START + timedelta(days=DAYS),
                assets=["BTC", "ETH"],
                seed=1,
                config={**CONFIG, "agentIds": slugs},
                model_version="fake-model",
                prompt_version="decision-v4",
            )
            exp.agents = [ExperimentAgent(agent=agents[slug]) for slug in slugs]
            s.add(exp)
            s.commit()
            self.experiments.append(exp.id)
            return exp.id

    def cached(self, server: Server) -> ClientFactory:
        return lambda exp: CachedChatClient(
            ServerClient(server, exp.model_version, exp.seed), self.sessions
        )

    def run(self, exp_id: uuid.UUID, clients: ClientFactory) -> None:
        ExperimentRunner(self.sessions, self.settings, clients)(exp_id)

    def record(self, exp_id: uuid.UUID) -> dict[str, Any]:
        with self.sessions() as s:
            exp = s.get(Experiment, exp_id)
            assert exp is not None
            return {**_record(s, exp_id), "status": exp.status}

    def cached_answers(self) -> int:
        with self.sessions() as s:
            return s.scalar(select(func.count()).select_from(LlmResponse)) or 0

    def clear_cache(self) -> None:
        with self.sessions() as s:
            s.execute(delete(LlmResponse))
            s.commit()

    def killed_and_resumed(self, clients: Callable[[Server], ClientFactory]) -> dict[str, Any]:
        """A run whose process dies on day 5 between the two LLM agents' answers, then a fresh
        runner on the same (still running) server."""
        server = Server(dies_at=KILLED_AT)
        exp_id = self.experiment()
        with pytest.raises(Crash):
            self.run(exp_id, clients(server))
        partial = self.record(exp_id)
        assert partial["status"] is ExperimentStatus.RUNNING
        assert partial["last_day"] == START + timedelta(days=5)  # day 5 rolled back as a whole
        assert len(partial["decisions"]) == 3 * 5
        assert server.answers == KILLED_AT - 1  # ... but the server did answer its first agent
        server.dies_at = None
        self.run(exp_id, clients(server))
        self.answers = server.answers
        return self.record(exp_id)


def plain(server: Server) -> ClientFactory:
    return lambda exp: ServerClient(server, exp.model_version, exp.seed)


@pytest.fixture
def lab(db_engine: Engine, settings: Settings, snapshot: Path) -> Iterator[Lab]:
    lab = Lab(db_engine, settings)
    try:
        yield lab
    finally:  # committed rows: removed whatever the test did
        with lab.sessions() as s:
            s.execute(delete(Experiment).where(Experiment.id.in_(lab.experiments)))
            s.execute(delete(User).where(User.id == lab.owner_id))
            s.execute(delete(LlmResponse))
            s.commit()


def straight(lab: Lab) -> dict[str, Any]:
    """The reference: an uninterrupted run on a fresh server with an empty cache."""
    server = Server()
    exp_id = lab.experiment()
    lab.run(exp_id, lab.cached(server))
    record = lab.record(exp_id)
    assert record["status"] is ExperimentStatus.COMPLETED
    assert len(record["decisions"]) == 3 * DAYS
    assert server.answers == lab.cached_answers() == LLM_AGENTS * DAYS
    return record


@pytest.mark.db
def test_same_seed_and_cache_repeat_a_run_bit_for_bit(lab: Lab) -> None:
    """F3: the server would answer differently the second time, but it is not asked."""
    first = straight(lab)
    server = Server()
    again = lab.experiment()
    lab.run(again, lab.cached(server))
    assert lab.record(again) == first
    assert server.answers == 0
    assert lab.cached_answers() == LLM_AGENTS * DAYS

    # The cache is what made it repeat: without it the same configuration on the same kind
    # of server (which has now answered before) is another run.
    busy = Server()
    busy.answers = 3
    uncached = lab.experiment()
    lab.run(uncached, plain(busy))
    assert lab.record(uncached) != first
    assert lab.cached_answers() == LLM_AGENTS * DAYS  # an injected client writes nothing


@pytest.mark.db
def test_killed_and_resumed_run_with_cache_is_bit_for_bit(lab: Lab) -> None:
    """#72: the day the process died on is replayed with the answers it had already got."""
    uninterrupted = straight(lab)
    lab.clear_cache()
    resumed = lab.killed_and_resumed(lab.cached)
    assert resumed == uninterrupted
    assert lab.answers == LLM_AGENTS * DAYS  # nothing was asked twice
    assert lab.cached_answers() == LLM_AGENTS * DAYS


@pytest.mark.db
def test_killed_and_resumed_run_without_cache_differs(lab: Lab) -> None:
    """The same kill without the cache: the first agent's request of day 5 is asked again, the
    server answers it differently, and the run is no longer the uninterrupted one. Without a
    kill the cache changes nothing."""
    uninterrupted = straight(lab)
    lab.clear_cache()
    server = Server()
    exp_id = lab.experiment()
    lab.run(exp_id, plain(server))
    assert lab.record(exp_id) == uninterrupted

    resumed = lab.killed_and_resumed(plain)
    assert resumed["status"] is ExperimentStatus.COMPLETED
    assert resumed != uninterrupted
    assert lab.answers == LLM_AGENTS * DAYS + 1  # the answer lost with the day, asked again
    day5 = START + timedelta(days=5)
    before = [d for d in resumed["decisions"] if d[1] < day5]
    assert before == [d for d in uninterrupted["decisions"] if d[1] < day5]
    assert lab.cached_answers() == 0
