# Polars 2 signatures are partially unknown to strict pyright (see mindex.sim.market).
# pyright: reportUnknownMemberType=false
"""Extreme volatility (NF2): -90 % and +500 % days, a price near zero, a collapse while fully
invested. The simulator, the metrics and the stored rows must stay consistent through them."""

import json
import math
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from mindex.api import security
from mindex.api.app import create_app
from mindex.api.deps import get_job_queue
from mindex.config import Settings, get_settings
from mindex.data.snapshot import SCHEMA, write_snapshot
from mindex.db.models import (
    DecisionRow,
    Experiment,
    ExperimentStatus,
    PortfolioSnapshot,
    TradeRow,
    User,
    UserRole,
)
from mindex.db.session import get_session
from mindex.domain.decision import Allocation, Asset, Decision
from mindex.evaluation.report import herd, summarise
from mindex.services.runner import ExperimentRunner
from mindex.sim.engine import (
    ExecutionCosts,
    Fill,
    Observation,
    Portfolio,
    Side,
    SimState,
    Simulator,
    rebalance,
)
from mindex.sim.market import MarketData

FIRST_DAY = date(2025, 1, 1)
# `trades.quantity` is numeric(28, 10) and `trades.price` numeric(20, 8), both CHECK > 0:
# a fill that rounds to zero at that scale cannot be stored.
QUANTITY_SCALE = Decimal("1e-10")
PRICE_SCALE = Decimal("1e-8")


def frame(
    closes: Mapping[Asset, Sequence[float]], *, gap: bool, start: date = FIRST_DAY
) -> pl.DataFrame:
    """Candles for the given closes. `gap=False`: a day opens at the previous close and moves
    intraday; `gap=True`: the whole move happens overnight (open == close), so orders placed
    at the previous close execute at the new price."""
    rows: list[dict[str, object]] = []
    for asset, series in closes.items():
        for i, close in enumerate(series):
            open_ = close if gap or i == 0 else series[i - 1]
            rows.append(
                {
                    "asset": str(asset),
                    "day": start + timedelta(days=i),
                    "open": open_,
                    "high": max(open_, close),
                    "low": min(open_, close),
                    "close": close,
                    "volume": 1000.0,
                    "fear_greed": 50,
                    "funding_rate": 0.0001,
                }
            )
    return pl.DataFrame(rows, schema=SCHEMA)


def path(start: float, moves: Mapping[int, float], days: int) -> list[float]:
    """`start`, multiplied by `moves[i]` on day `i` and by a +-1 % wiggle on the other days."""
    out = [start]
    for i in range(1, days):
        out.append(out[-1] * moves.get(i, 1.01 if i % 2 else 0.99))
    return out


DAYS = 30
SCENARIOS: dict[str, dict[Asset, list[float]]] = {
    "crash_90": {
        Asset.BTC: path(100_000.0, {10: 0.1}, DAYS),
        Asset.ETH: path(3_000.0, {}, DAYS),
    },
    "spike_500": {
        Asset.BTC: path(100_000.0, {10: 6.0}, DAYS),
        Asset.ETH: path(3_000.0, {}, DAYS),
    },
    "crash_then_spike": {
        Asset.BTC: path(100_000.0, {5: 0.1, 6: 6.0, 12: 0.1, 13: 0.1, 20: 6.0}, DAYS),
        Asset.ETH: path(3_000.0, {5: 6.0, 6: 0.1, 14: 6.0}, DAYS),
    },
    # ETH loses seven orders of magnitude (3000 -> 0.0003) while BTC stays expensive: an
    # agent that held ETH is left with a fraction of a cent to trade BTC with.
    "price_near_zero": {
        Asset.BTC: path(100_000.0, {}, DAYS),
        Asset.ETH: path(3_000.0, dict.fromkeys(range(8, 15), 0.1), DAYS),
    },
    "everything_collapses": {
        Asset.BTC: path(100_000.0, {10: 0.01, 11: 0.01}, DAYS),
        Asset.ETH: path(3_000.0, {10: 0.01, 11: 0.01}, DAYS),
    },
}


class Scripted:
    """All in one allocation, or (with `rotate`) all in the next asset every day."""

    def __init__(
        self, agent_id: str, weights: Mapping[Asset, float] | None, *, rotate: bool = False
    ) -> None:
        self.agent_id = agent_id
        self.weights = weights
        self.rotate = rotate

    def decide(self, obs: Observation) -> Decision | None:
        if self.weights is None:
            return None
        weights = dict(self.weights)
        if self.rotate:
            assets = obs.view.assets
            weights = {assets[obs.step % len(assets)]: 1.0}
        return Decision(
            allocations=[Allocation(asset=a, weight=w) for a, w in weights.items()],
            confidence=0.5,
            rationale="scripted test decision",
        )


def scripted_agents() -> list[Scripted]:
    return [
        Scripted("all-btc", {Asset.BTC: 1.0}),
        Scripted("all-eth", {Asset.ETH: 1.0}),
        Scripted("half-half", {Asset.BTC: 0.5, Asset.ETH: 0.5}),
        Scripted("rotating", {}, rotate=True),
        Scripted("cash", None),
    ]


def storable(fill: Fill) -> bool:
    """Whether the runner's `TradeRow` for this fill passes the `trades` CHECK constraints."""
    quantity = Decimal(repr(fill.quantity)).quantize(QUANTITY_SCALE)
    price = Decimal(repr(fill.price)).quantize(PRICE_SCALE)
    return quantity > 0 and price > 0 and fill.fee >= 0


@pytest.mark.parametrize("gap", [False, True], ids=["intraday", "overnight-gap"])
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_books_stay_consistent_through_extreme_moves(scenario: str, gap: bool) -> None:
    market = MarketData.from_frame(frame(SCENARIOS[scenario], gap=gap))
    agents = scripted_agents()
    sim = Simulator(market, agents)
    state = sim.initial_state()
    while state.t < len(market) - 1:
        t = state.t
        open_next = {a: market.bars[a][t + 1].open for a in market.assets}
        close_next = {a: market.bars[a][t + 1].close for a in market.assets}
        before = {k: (b.portfolio, len(b.fills)) for k, b in state.books.items()}
        state = sim.step(state)
        for agent_id, book in state.books.items():
            pf = book.portfolio
            assert 0 <= pf.cash < math.inf, (agent_id, t)
            assert all(math.isfinite(q) and q > 0 for q in pf.holdings.values()), (agent_id, t)
            # Equity is cash plus positions at the close, never negative, never NaN.
            marked = pf.cash + sum(q * close_next[a] for a, q in pf.holdings.items())
            assert book.equity[-1] == pytest.approx(marked, rel=1e-12)
            assert 0 < book.equity[-1] < math.inf
            assert -1e-12 <= book.invested[-1] <= 1 + 1e-12
            # Long-only without leverage: trading never creates value at the execution price.
            old, n_fills = before[agent_id]
            assert pf.value(open_next) <= old.value(open_next) * (1 + 1e-12)
            for fill in book.fills[n_fills:]:
                assert storable(fill), (agent_id, t, fill)
                assert fill.quantity * fill.price >= 0

    summaries = [summarise(a.agent_id, "rule", state.books[a.agent_id]) for a in agents]
    for s in summaries:
        assert math.isfinite(s.sharpe), s
        assert 0 <= s.max_drawdown < 1, s
        assert -1 < s.total_return < math.inf, s
        assert 0 <= s.fees < math.inf, s
    correlation = herd(state.books, [a.agent_id for a in agents])
    assert correlation is not None
    assert -1 <= correlation <= 1
    # The checkpoint survives the extreme values bit for bit (strict JSON: no NaN/Infinity).
    raw = state.to_json()
    json.loads(raw, parse_constant=pytest.fail)
    assert SimState.from_json(raw) == state


def test_fully_invested_agent_takes_the_whole_crash_and_nothing_more() -> None:
    """-90 % in one day while 100 % in BTC: equity falls 90 %, the position is untouched
    (no forced sale, no negative cash) and the drawdown is the crash."""
    closes = {Asset.BTC: [100.0, 100.0, 100.0, 10.0, 10.0], Asset.ETH: [50.0] * 5}
    market = MarketData.from_frame(frame(closes, gap=False))
    free = ExecutionCosts(commission_rate=0.0, slippage_bps=0.0)
    state = Simulator(market, [Scripted("all-btc", {Asset.BTC: 1.0})], costs=free).run()
    book = state.books["all-btc"]
    assert book.portfolio.holdings == {Asset.BTC: pytest.approx(100.0)}
    assert book.portfolio.cash == pytest.approx(0.0, abs=1e-9)
    assert book.equity == pytest.approx([10_000.0, 10_000.0, 10_000.0, 1_000.0, 1_000.0])
    assert len(book.fills) == 1  # the entry; the crash triggers no trade
    summary = summarise("all-btc", "rule", book)
    assert summary.max_drawdown == pytest.approx(0.9)
    assert summary.total_return == pytest.approx(-0.9)
    assert summary.sharpe < 0


def test_a_500_percent_day_is_booked_once_and_rebalanced_without_leverage() -> None:
    closes = {Asset.BTC: [100.0, 100.0, 600.0, 600.0, 600.0], Asset.ETH: [50.0] * 5}
    market = MarketData.from_frame(frame(closes, gap=False))
    free = ExecutionCosts(commission_rate=0.0, slippage_bps=0.0)
    agent = Scripted("half-half", {Asset.BTC: 0.5, Asset.ETH: 0.5})
    book = Simulator(market, [agent], costs=free).run().books["half-half"]
    # 5 000 in BTC becomes 30 000, ETH stays 5 000; rebalancing afterwards moves, not adds.
    assert book.equity == pytest.approx([10_000.0, 10_000.0, 35_000.0, 35_000.0, 35_000.0])
    assert book.portfolio.weights({Asset.BTC: 600.0, Asset.ETH: 50.0}) == pytest.approx(
        {Asset.BTC: 0.5, Asset.ETH: 0.5}
    )
    assert book.portfolio.cash == pytest.approx(0.0, abs=1e-6)
    summary = summarise("half-half", "rule", book)
    assert summary.max_drawdown == 0
    assert 0 < summary.sharpe < math.inf


@pytest.mark.parametrize("equity", [1.0, 1e-2, 1e-4, 1e-6, 1e-9])
def test_what_is_left_after_a_collapse_never_trades_unstorable_dust(equity: float) -> None:
    """After a collapse the whole book may be worth less than a cent. Moving it into an
    expensive asset must either fill a quantity the `trades` table can hold or not trade."""
    prices = {Asset.BTC: 100_000.0, Asset.ETH: 0.0003}
    in_eth = Portfolio(0.0, {Asset.ETH: equity / prices[Asset.ETH]})
    in_btc = Portfolio(0.0, {Asset.BTC: equity / prices[Asset.BTC]})
    for start, target in (
        (in_eth, Asset.BTC),
        (Portfolio(equity), Asset.BTC),
        (in_btc, Asset.ETH),  # the sell side: a BTC quantity too small to store
    ):
        after, fills = rebalance(start, {target: 1.0}, prices, ExecutionCosts(), FIRST_DAY)
        assert after.cash >= 0
        assert all(q > 0 for q in after.holdings.values())
        assert after.value(prices) <= start.value(prices)
        assert all(storable(f) for f in fills), fills
        if any(f.side is Side.BUY for f in fills):
            assert after.holdings[target] > 0


# ------------------------------------------------------- through the runner, into the DB

PASSWORD = "dogru-parola-123"
SNAPSHOT_START = date(2025, 8, 1)
START, END = date(2025, 10, 1), date(2025, 11, 20)  # validation split
OFFSET = (START - SNAPSHOT_START).days
SWITCH_DAY = 35  # experiment day from which the fake LLM leaves the collapsed asset
RUN_CLOSES = {
    # -90 % on experiment day 9, +500 % on day 19.
    Asset.BTC: path(100_000.0, {OFFSET + 9: 0.1, OFFSET + 19: 6.0}, 130),
    # x0.1 a day on experiment days 24-33: 3000 -> 0.0000003.
    Asset.ETH: path(3_000.0, dict.fromkeys(range(OFFSET + 24, OFFSET + 34), 0.1), 130),
}


class KnifeCatcher:
    """Fake LLM: all in the worst 7-day performer (so fully invested in the asset that
    collapses), then from `SWITCH_DAY` all in the best one (trading what little is left)."""

    def complete(self, messages: list[dict[str, str]], *, schema: Mapping[str, Any]) -> str:
        user = json.loads(messages[-1]["content"])
        ranked = sorted(user["assets"].items(), key=lambda kv: kv[1]["return_7d_pct"] or 0.0)
        pick = ranked[0][0] if user["day"] < SWITCH_DAY else ranked[-1][0]
        return json.dumps(
            {
                "allocations": [{"asset": pick, "weight": 1.0}],
                "confidence": 0.9,
                "rationale": f"Sahte karar, gün {user['day']}: tamamı {pick}.",
            }
        )


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    write_snapshot(frame(RUN_CLOSES, gap=False, start=SNAPSHOT_START), tmp_path, source="synthetic")
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        jwt_secret=SecretStr("x" * 64),
        llm_model="fake-model",
        snapshot_dir=tmp_path,
    )


class ListQueue:
    def __init__(self) -> None:
        self.jobs: list[uuid.UUID] = []

    def submit(self, experiment_id: uuid.UUID) -> None:
        self.jobs.append(experiment_id)


@pytest.fixture
def api(db_session: Session, settings: Settings) -> Iterator[TestClient]:
    app = create_app()

    def session_override() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_job_queue] = ListQueue
    with TestClient(app) as c:
        db_session.add(
            User(
                email="arastirmaci@mindex.dev",
                password_hash=security.hash_password(PASSWORD),
                role=UserRole.RESEARCHER,
            )
        )
        db_session.commit()
        login = {"email": "arastirmaci@mindex.dev", "password": PASSWORD}
        c.headers["Authorization"] = (
            f"Bearer {c.post('/api/auth/login', json=login).json()['token']}"
        )
        yield c


@pytest.mark.db
def test_run_through_extreme_volatility_stores_consistent_rows(
    api: TestClient, db_session: Session, settings: Settings
) -> None:
    """The whole path (runner, CHECK constraints, report) on -90 %, +500 % and a 10^10-fold
    collapse an LLM agent is fully invested in."""
    agent_ids = ["equal-weight", "ma-cross", "buy-hold-btc", "llm-momentum"]
    config = {
        "name": "Aşırı oynaklık testi",
        "mode": "replay",
        "condition": "C0",
        "startDate": START.isoformat(),
        "endDate": END.isoformat(),
        "assets": ["BTC", "ETH"],
        "agentIds": agent_ids,
        "seed": 7,
        "commissionRate": 0.001,
        "slippageBps": 5,
    }
    created = api.post("/api/experiments", json=config)
    assert created.status_code == 201, created.text
    exp_id = uuid.UUID(created.json()["id"])
    assert api.post(f"/api/experiments/{exp_id}/start").status_code == 200
    sessions: Callable[[], Session] = sessionmaker(
        bind=db_session.connection(),
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    ExperimentRunner(sessions, settings, lambda exp: KnifeCatcher())(exp_id)

    db_session.expire_all()
    exp = db_session.get(Experiment, exp_id)
    assert exp is not None
    # A violated CHECK constraint (negative cash, zero quantity, ...) fails the run.
    assert exp.status is ExperimentStatus.COMPLETED
    slug = {ea.id: ea.agent.slug for ea in exp.agents}

    closes = {
        asset: dict(
            zip((SNAPSHOT_START + timedelta(days=i) for i in range(130)), series, strict=True)
        )
        for asset, series in RUN_CLOSES.items()
    }
    snapshots = list(
        db_session.scalars(
            select(PortfolioSnapshot).where(PortfolioSnapshot.experiment_agent_id.in_(list(slug)))
        )
    )
    assert len(snapshots) == len(agent_ids) * ((END - START).days + 1)
    for snap in snapshots:
        assert snap.cash >= 0
        assert snap.equity >= 0
        assert all(q > 0 for q in snap.holdings.values())
        positions = sum(q * closes[Asset(a)][snap.day] for a, q in snap.holdings.items())
        assert float(snap.equity) == pytest.approx(float(snap.cash) + positions, abs=0.011)

    trades = db_session.execute(
        select(TradeRow, DecisionRow.experiment_agent_id)
        .join(DecisionRow, TradeRow.decision_id == DecisionRow.id)
        .where(DecisionRow.experiment_agent_id.in_(list(slug)))
    ).all()
    assert all(t.quantity > 0 and t.price > 0 and t.fee >= 0 for t, _ in trades)
    # The fake LLM rode ETH to (almost) zero and sold what was left of it afterwards.
    last = {slug[s.experiment_agent_id]: s for s in snapshots if s.day == END}
    assert last["llm-momentum"].equity < Decimal("0.01")
    llm_trades = [t for t, ea in trades if slug[ea] == "llm-momentum"]
    collapsed = START + timedelta(days=SWITCH_DAY)
    assert any(
        t.asset == "ETH" and t.side == "sell" and t.executed_at.date() > collapsed
        for t in llm_trades
    )

    state = SimState.from_json(json.dumps(exp.checkpoint))
    assert state.books["llm-momentum"].equity[-1] > 0

    report = api.get(f"/api/experiments/{exp_id}/report")
    assert report.status_code == 200, report.text
    for row in report.json()["agents"]:
        assert math.isfinite(row["sharpe"]), row
        assert 0 <= row["maxDrawdown"] < 1, row
        assert -1 < row["totalReturn"] < math.inf, row
    by_id = {row["agentId"]: row for row in report.json()["agents"]}
    assert by_id["llm-momentum"]["maxDrawdown"] > 0.999999
    assert by_id["buy-hold-btc"]["maxDrawdown"] == pytest.approx(0.9, abs=0.02)
    assert api.get(f"/api/experiments/{exp_id}/timeline").status_code == 200
    for agent_id in agent_ids:
        detail = api.get(f"/api/experiments/{exp_id}/agents/{agent_id}")
        assert detail.status_code == 200, detail.text
