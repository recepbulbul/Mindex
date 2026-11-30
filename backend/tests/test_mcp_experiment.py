# Fixtures are imported from test_runner, so parameters of the same name redefine them.
# ruff: noqa: F811
"""MCP guests in a recorded experiment (F9): the guest's orders reach the runner through the
MCP tools and are recorded like any other agent's decisions; a missing order is a hold;
nothing after the decision day (and nothing of the sealed test set) is readable; a resumed
run is bit for bit an uninterrupted one."""

import threading
import time
import uuid
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session, sessionmaker
from starlette.testclient import TestClient as McpClient

from conftest import synthetic_frame
from mindex import cli
from mindex.config import Settings
from mindex.data.snapshot import write_snapshot
from mindex.data.splits import SealedTestSetError, Split
from mindex.db.models import (
    AgentRow,
    DecisionRow,
    Experiment,
    ExperimentAgent,
    ExperimentStatus,
    GuestOrder,
    User,
    UserRole,
)
from mindex.domain.decision import Decision
from mindex.mcp.auth import issue_agent_token
from mindex.mcp.experiment import ExperimentSession
from mindex.mcp.server import build_server
from mindex.services.runner import ExperimentRunner, resume_interrupted
from test_runner import (  # fixtures and helpers shared with the runner tests
    CONFIG,
    END,
    START,
    Crash,
    FakeChat,
    ListQueue,
    _record,  # pyright: ignore[reportPrivateUsage]
    _started,  # pyright: ignore[reportPrivateUsage]
    _status,  # pyright: ignore[reportPrivateUsage]
    api,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    fake_clients,
    jobs,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    researcher,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    sessions,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    snapshot,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)

pytestmark = pytest.mark.db

GUEST = "mcp-guest"
URL = "http://127.0.0.1:8765"
DAY = timedelta(days=1)
DAYS = (END - START).days  # decision days START..END-1
ORDER: dict[str, Any] = {"confidence": 0.6, "rationale": "trend following on the leader"}
ALL_IN_A = [{"asset": "ASSET_A", "weight": 1.0}]  # ASSET_A is BTC


@pytest.fixture
def settings(snapshot: Path) -> Settings:
    """As in test_runner, but the runner does not wait for a guest's order (no sleeping)."""
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        jwt_secret=SecretStr("x" * 64),
        llm_model="fake-model",
        snapshot_dir=snapshot,
        mcp_order_timeout_seconds=0,
    )


class Seat:
    """The MCP server of one experiment over HTTP, as the external agent reaches it."""

    def __init__(self, http: McpClient, settings: Settings, experiment_id: uuid.UUID) -> None:
        self.http = http
        self.token = issue_agent_token(settings, GUEST, DAY, experiment_id)

    def post(self, tool: str, arguments: dict[str, Any], token: str | None = None) -> Any:
        headers = {
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {token or self.token}",
        }
        params = {"name": tool, "arguments": arguments}
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
        return self.http.post("/mcp", json=body, headers=headers)

    def call(self, tool: str, **arguments: Any) -> dict[str, Any]:
        response = self.post(tool, arguments)
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()["result"]
        return result

    def ok(self, tool: str, **arguments: Any) -> dict[str, Any]:
        result = self.call(tool, **arguments)
        assert result["isError"] is False, result
        data: dict[str, Any] = result["structuredContent"]
        return data

    def refused(self, tool: str, **arguments: Any) -> str:
        result = self.call(tool, **arguments)
        assert result["isError"] is True, result
        text: str = result["content"][0]["text"]
        return text


@contextmanager
def seat(
    sessions: Callable[[], Session], settings: Settings, experiment_id: uuid.UUID
) -> Generator[Seat]:
    session = ExperimentSession(sessions, settings, experiment_id)
    app = build_server(session, settings, url=URL).streamable_http_app(
        json_response=True, stateless_http=True
    )
    with McpClient(app, base_url=URL) as http:
        yield Seat(http, settings, experiment_id)


def _guest_decisions(db: Session, exp_id: uuid.UUID) -> list[tuple[Any, ...]]:
    return [d for d in _record(db, exp_id)["decisions"] if d[0] == GUEST]


def _orders_stored(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(GuestOrder)) or 0


# ---------------------------------------------------------------- start


def test_an_experiment_with_an_mcp_guest_starts(
    api: TestClient, researcher: dict[str, str], jobs: ListQueue
) -> None:
    exp_id = _started(api, researcher, agentIds=[GUEST, "equal-weight"])
    assert jobs.jobs == [exp_id]
    agents = {a["id"]: a["available"] for a in api.get("/api/agents", headers=researcher).json()}
    assert agents[GUEST] is True


# ---------------------------------------------------------------- orders become decisions


def test_guest_orders_are_recorded_like_any_agents_decisions(
    api: TestClient,
    researcher: dict[str, str],
    db_session: Session,
    sessions: Callable[[], Session],
    settings: Settings,
) -> None:
    exp_id = _started(api, researcher, agentIds=[GUEST, "equal-weight"])
    runner = ExperimentRunner(sessions, settings, fake_clients())
    with seat(sessions, settings, exp_id) as guest:
        # Before the runner's first day the guest already sees day 0 and can order for it.
        assert guest.ok("get_market_data")["day"] == 0
        assert guest.ok("get_portfolio") == {
            "agent_id": GUEST,
            "day": 0,
            "equity": 10_000.0,
            "cash": 10_000.0,
            "weights": {},
            "cash_weight": 1,
        }
        # A second order on the same day replaces the first.
        guest.ok("place_order", allocations=[{"asset": "ASSET_B", "weight": 1.0}], **ORDER)
        assert guest.ok("place_order", allocations=ALL_IN_A, **ORDER) == {
            "accepted": True,
            "day": 0,
            "day_advanced": False,  # the runner moves the day, not the order
            "waiting_for_agents": 0,
        }
        runner.run(exp_id, max_days=1)

        # Day 0's order executed at day 1's open, with the experiment's costs.
        assert guest.ok("get_market_data")["day"] == 1
        after = guest.ok("get_portfolio")
        assert after["weights"].keys() == {"ASSET_A"}
        assert after["weights"]["ASSET_A"] > 0.99
        assert after["equity"] < 10_000 * 1.01  # paid commission and slippage on the way in

        # Day 1: no order. Day 2: back to cash, placed "late" (after day 1 was decided).
        runner.run(exp_id, max_days=1)
        assert guest.ok("place_order", allocations=[], **ORDER)["day"] == 2
        runner.run(exp_id, max_days=1)
        assert guest.ok("get_portfolio")["weights"] == {}

        runner.run(exp_id)  # the guest stays silent to the end
        assert _status(db_session, exp_id) is ExperimentStatus.COMPLETED
        assert guest.ok("get_market_data")["finished"] is True
        assert "Oturum bitti" in guest.refused("place_order", allocations=ALL_IN_A, **ORDER)

    rec = _record(db_session, exp_id)
    decisions = _guest_decisions(db_session, exp_id)
    assert len(decisions) == DAYS  # one row per decision day, as for every agent
    # (slug, day, weights, confidence, rationale, regime, attempts, held, failures)
    assert decisions[0][1:5] == (START, '{"BTC": 1.0}', Decimal("0.600"), ORDER["rationale"])
    assert [d[7] for d in decisions[:3]] == [False, True, False]
    # The missing order of day 1 is a hold: the weights of the day, nothing invented.
    held = decisions[1]
    assert (held[3], held[4], held[6], held[8]) == (None, None, 1, [])
    assert '"BTC": 0.9' in held[2] or '"BTC": 1.0' in held[2]
    assert all(d[7] for d in decisions[3:])
    trades = [t for t in rec["trades"] if t[0] == GUEST]
    assert [(t[1], t[2], str(t[3])) for t in trades] == [
        (START, "BTC", "buy"),
        (START + 2 * DAY, "BTC", "sell"),
    ]
    assert len([s for s in rec["snapshots"] if s[0] == GUEST]) == DAYS + 1


def test_orders_follow_the_portfolio_rules(
    api: TestClient,
    researcher: dict[str, str],
    db_session: Session,
    sessions: Callable[[], Session],
    settings: Settings,
) -> None:
    exp_id = _started(api, researcher, agentIds=[GUEST, "equal-weight"])
    with seat(sessions, settings, exp_id) as guest:
        too_much = [{"asset": "ASSET_A", "weight": 0.7}, {"asset": "ASSET_B", "weight": 0.7}]
        assert "no leverage" in guest.refused("place_order", allocations=too_much, **ORDER)
        short = [{"asset": "ASSET_A", "weight": -0.5}]
        assert "greater than or equal to 0" in guest.refused(
            "place_order", allocations=short, **ORDER
        )
        assert "403" in guest.refused(
            "place_order", allocations=ALL_IN_A, agent_id="equal-weight", **ORDER
        )
    assert _orders_stored(db_session) == 0  # a refused order is not an order
    ExperimentRunner(sessions, settings, fake_clients()).run(exp_id, max_days=1)
    assert [d[7] for d in _guest_decisions(db_session, exp_id)] == [True]


def test_runner_waits_for_the_order_until_the_timeout(
    api: TestClient,
    researcher: dict[str, str],
    db_session: Session,
    sessions: Callable[[], Session],
    settings: Settings,
) -> None:
    exp_id = _started(api, researcher, agentIds=[GUEST, "equal-weight"])
    patient = settings.model_copy(update={"mcp_order_timeout_seconds": 60.0})
    with seat(sessions, settings, exp_id) as guest:
        naps: list[float] = []

        def order_on_the_second_poll(seconds: float) -> None:
            naps.append(seconds)
            if len(naps) == 2:
                guest.ok("place_order", allocations=ALL_IN_A, **ORDER)

        runner = ExperimentRunner(sessions, patient, fake_clients(), sleep=order_on_the_second_poll)
        runner.run(exp_id, max_days=1)
    assert len(naps) == 2  # it polled, and stopped as soon as the order was there
    (decision,) = _guest_decisions(db_session, exp_id)
    assert (decision[2], decision[7]) == ('{"BTC": 1.0}', False)

    # With no time to wait the runner never sleeps: the guest holds at once.
    ExperimentRunner(sessions, settings, fake_clients(), sleep=naps.append).run(exp_id, max_days=1)
    assert len(naps) == 2
    assert [d[7] for d in _guest_decisions(db_session, exp_id)] == [False, True]


# ---------------------------------------------------------------- look-ahead and the seal


def _snapshot_with(tmp_path: Path, name: str, change_from: date) -> Path:
    """The `snapshot` fixture's prices, with every close from `change_from` on doubled."""
    df = pl.concat(
        [synthetic_frame(date(2025, 8, 1), 130), synthetic_frame(date(2026, 3, 1), 90)]
    ).unique(["asset", "day"], keep="first")
    late = pl.col("day") >= change_from
    df = df.with_columns(
        pl.when(late).then(pl.col("close") * 2).otherwise(pl.col("close")).alias("close"),
        pl.when(late).then(pl.col("high") * 2).otherwise(pl.col("high")).alias("high"),
    )
    write_snapshot(df, tmp_path / name, source="synthetic")
    return tmp_path / name


def test_guest_cannot_see_past_the_decision_day(
    api: TestClient,
    researcher: dict[str, str],
    sessions: Callable[[], Session],
    settings: Settings,
    tmp_path: Path,
) -> None:
    """Markets that differ only after the decision day give identical answers on that day."""
    exp_id = _started(api, researcher, agentIds=[GUEST, "equal-weight"])
    ExperimentRunner(sessions, settings, fake_clients()).run(exp_id, max_days=5)
    today = START + 5 * DAY

    def answers(snapshot_dir: Path) -> list[dict[str, Any]]:
        other = settings.model_copy(update={"snapshot_dir": snapshot_dir})
        with seat(sessions, other, exp_id) as guest:
            return [guest.call("get_market_data"), guest.call("get_portfolio")]

    same_until_today = answers(_snapshot_with(tmp_path, "tomorrow", today + DAY))
    assert same_until_today == answers(settings.snapshot_dir)
    assert same_until_today[0]["structuredContent"]["day"] == 5
    # The check has teeth: a change on the decision day itself is visible.
    assert answers(_snapshot_with(tmp_path, "today", today)) != same_until_today


def test_guest_never_reads_the_sealed_test_window(
    db_session: Session,
    researcher: dict[str, str],
    sessions: Callable[[], Session],
    settings: Settings,
) -> None:
    # Bypass the API (which refuses this period), as test_runner does for the runner.
    owner = db_session.scalar(select(User))
    assert owner is not None
    agents = {a.slug: a for a in db_session.scalars(select(AgentRow))}
    exp = Experiment(
        owner_id=owner.id,
        name="Mühür ihlali",
        mode="replay",
        condition="C0",
        status=ExperimentStatus.QUEUED,
        start_date=date(2026, 3, 20),  # starts before the seal, runs into it
        end_date=date(2026, 4, 10),
        assets=["BTC", "ETH"],
        seed=1,
        config={**CONFIG, "agentIds": [GUEST, "equal-weight"]},
        model_version="fake-model",
        prompt_version="decision-v1",
    )
    exp.agents = [
        ExperimentAgent(agent=agents[GUEST]),
        ExperimentAgent(agent=agents["equal-weight"]),
    ]
    db_session.add(exp)
    db_session.commit()
    with pytest.raises(SealedTestSetError):
        ExperimentSession(sessions, settings, exp.id)
    ExperimentRunner(sessions, settings, fake_clients())(exp.id)
    assert _status(db_session, exp.id) is ExperimentStatus.FAILED
    assert _record(db_session, exp.id)["decisions"] == []


# ---------------------------------------------------------------- authorisation


def test_token_must_be_for_this_experiment(
    api: TestClient,
    researcher: dict[str, str],
    sessions: Callable[[], Session],
    settings: Settings,
) -> None:
    exp_id = _started(api, researcher, agentIds=[GUEST, "equal-weight"])
    with seat(sessions, settings, exp_id) as guest:
        assert guest.post("get_portfolio", {}).status_code == 200
        for token in (
            issue_agent_token(settings, GUEST, DAY),  # an arena token of the same agent
            issue_agent_token(settings, GUEST, DAY, uuid.uuid4()),  # another experiment's
            issue_agent_token(settings, "equal-weight", DAY, exp_id),  # not a guest
        ):
            assert guest.post("get_portfolio", {}, token).status_code == 401


def test_cli_serves_an_experiments_guests(
    api: TestClient,
    researcher: dict[str, str],
    sessions: Callable[[], Session],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr("mindex.db.session.get_sessionmaker", lambda: sessions)
    exp_id = _started(api, researcher, agentIds=[GUEST, "equal-weight"])
    cli.main(["mcp", "token", "--agent", GUEST, "--experiment", str(exp_id)])
    token = capsys.readouterr().out.strip()
    app = cli.mcp_app(Path("unused"), Split.VALIDATION, [], "127.0.0.1", 8765, None, exp_id)
    with McpClient(app, base_url=URL) as http:
        seat_ = Seat(http, settings, exp_id)
        assert seat_.post("get_portfolio", {}, token).status_code == 200

    without_guest = _started(api, researcher, agentIds=["ma-cross", "equal-weight"])
    with pytest.raises(SystemExit, match="MCP"):
        cli.mcp_app(Path("unused"), Split.VALIDATION, [], "127.0.0.1", 8765, None, without_guest)


def test_an_accepted_order_is_never_for_a_day_already_decided(
    db_engine: Engine, snapshot: Path, settings: Settings
) -> None:
    """Real, committed rows, the runner and the MCP server on their own connections: the
    runner sees an order committed while it waits, and an order that arrives after the runner
    took the day's order waits for the day's commit and lands on the next day."""
    with Session(db_engine) as s:
        owner = User(email="konuk@mindex.dev", password_hash="x", role=UserRole.RESEARCHER)
        s.add(owner)
        s.flush()
        agents = {a.slug: a for a in s.scalars(select(AgentRow))}
        slugs = [GUEST, "llm-momentum"]  # the LLM agent decides after the guest
        exp = Experiment(
            owner_id=owner.id,
            name="Konuk yarışı",
            mode="replay",
            condition="C0",
            status=ExperimentStatus.QUEUED,
            start_date=START,
            end_date=START + timedelta(days=10),
            assets=["BTC", "ETH"],
            seed=1,
            config={**CONFIG, "agentIds": slugs},
            model_version="fake-model",
            prompt_version="decision-v1",
        )
        exp.agents = [ExperimentAgent(agent=agents[slug]) for slug in slugs]
        s.add(exp)
        s.commit()
        exp_id, owner_id = exp.id, owner.id

    def order(asset: str) -> Decision:
        return Decision.model_validate({"allocations": [{"asset": asset, "weight": 1.0}], **ORDER})

    polling, deciding, release = threading.Event(), threading.Event(), threading.Event()

    def nap(seconds: float) -> None:
        polling.set()
        time.sleep(0.02)

    class Gate(FakeChat):
        def complete(self, messages: list[dict[str, str]], *, schema: Mapping[str, Any]) -> str:
            deciding.set()  # the guest's order of the day has been taken
            release.wait(timeout=10)
            return super().complete(messages, schema=schema)

    factory = sessionmaker(db_engine, expire_on_commit=False)
    patient = settings.model_copy(update={"mcp_order_timeout_seconds": 30.0})
    runner = ExperimentRunner(factory, patient, lambda e: Gate(), sleep=nap)
    run = threading.Thread(target=runner.run, args=(exp_id,), kwargs={"max_days": 1})
    seats = ExperimentSession(factory, settings, exp_id)
    late = threading.Thread(target=seats.place_order, args=(GUEST, order("ETH")))
    try:  # committed rows: removed whatever fails below
        run.start()
        try:
            assert polling.wait(timeout=10)  # the runner is waiting for the order ...
            seats.place_order(GUEST, order("BTC"))
            assert deciding.wait(timeout=10)  # ... and went on as soon as it was committed
            late.start()
            late.join(timeout=0.5)
            assert late.is_alive()  # blocked: the day is being decided
        finally:
            release.set()
            run.join(timeout=30)
            if late.ident is not None:
                late.join(timeout=30)
        with Session(db_engine) as s:
            links = select(ExperimentAgent.id).where(ExperimentAgent.experiment_id == exp_id)
            decided = s.execute(
                select(DecisionRow.day, DecisionRow.target_weights)
                .join(ExperimentAgent, DecisionRow.experiment_agent_id == ExperimentAgent.id)
                .join(AgentRow)
                .where(ExperimentAgent.experiment_id == exp_id, AgentRow.slug == GUEST)
            ).all()
            assert [(d, w) for d, w in decided] == [(START, {"BTC": 1.0})]
            orders = s.execute(
                select(GuestOrder.day, GuestOrder.decision["allocations"][0]["asset"].astext)
                .where(GuestOrder.experiment_agent_id.in_(links))
                .order_by(GuestOrder.day)
            ).all()
            assert [(d, a) for d, a in orders] == [(START, "BTC"), (START + DAY, "ETH")]
    finally:
        with Session(db_engine) as s:
            s.execute(delete(Experiment).where(Experiment.id == exp_id))
            s.execute(delete(User).where(User.id == owner_id))
            s.commit()


# ---------------------------------------------------------------- resume (NF2)


def _place_orders(db: Session, exp_id: uuid.UUID) -> None:
    """The orders a guest placed over a whole run: two days out of three, changing weights."""
    link = db.scalar(
        select(ExperimentAgent)
        .join(AgentRow)
        .where(ExperimentAgent.experiment_id == exp_id, AgentRow.slug == GUEST)
    )
    assert link is not None
    for i in range(DAYS):
        if i % 3 == 2:
            continue  # no order: the guest holds
        allocations = [{"asset": "BTC", "weight": 0.1 * (i % 7)}, {"asset": "ETH", "weight": 0.2}]
        db.add(
            GuestOrder(
                experiment_agent_id=link.id,
                day=START + i * DAY,
                decision={"allocations": allocations, **ORDER, "rationale": f"guest order {i}"},
            )
        )
    db.commit()


def test_resume_with_a_guest_is_bit_for_bit(
    api: TestClient,
    researcher: dict[str, str],
    db_session: Session,
    sessions: Callable[[], Session],
    settings: Settings,
) -> None:
    agent_ids = [GUEST, "equal-weight", "llm-momentum"]
    straight = _started(api, researcher, agentIds=agent_ids)
    _place_orders(db_session, straight)
    ExperimentRunner(sessions, settings, fake_clients())(straight)

    resumed = _started(api, researcher, agentIds=agent_ids)
    _place_orders(db_session, resumed)
    ExperimentRunner(sessions, settings, fake_clients()).run(resumed, max_days=17)
    # A crash in the middle of day 35, after the guest's order of that day was read ...
    with pytest.raises(Crash):
        ExperimentRunner(sessions, settings, fake_clients(crash_on_day=35))(resumed)
    partial = _record(db_session, resumed)
    assert partial["last_day"] == START + timedelta(days=35)
    assert len(partial["decisions"]) == 3 * 35
    # ... and a fresh runner finishes from the checkpoint and the stored orders.
    queue = ListQueue()
    assert resume_interrupted(sessions, queue) == [resumed]
    ExperimentRunner(sessions, settings, fake_clients())(queue.jobs[0])
    assert _status(db_session, resumed) is ExperimentStatus.COMPLETED

    got = _record(db_session, resumed)
    assert got == _record(db_session, straight)
    guest = [d for d in got["decisions"] if d[0] == GUEST]
    assert [d[7] for d in guest] == [i % 3 == 2 for i in range(DAYS)]  # holds where no order
    assert guest[36][4] == "guest order 36"
    assert any(t[0] == GUEST for t in got["trades"])
    stored = db_session.scalar(select(func.count()).select_from(DecisionRow)) or 0
    assert stored == 2 * 3 * DAYS
