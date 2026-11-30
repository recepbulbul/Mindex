"""Live paper trading (F4): stream -> stored bars -> the runner's day loop -> the browser.

Binance is a fake (`Feed`): scripted WebSocket connections and a REST history on one
deterministic price path, behind the real `KlineStream`. Time is a fake clock. The LLM agents
talk to the runner tests' `FakeChat`.
"""

import json
import math
import random
import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from mindex.agents.llm import LLMUnavailableError
from mindex.api.app import create_server_app
from mindex.config import Settings
from mindex.data.sources import DAY_MS, to_ms
from mindex.data.splits import SPLITS, SealedTestSetError, Split
from mindex.data.stream import Kline, KlineStream
from mindex.db.models import DecisionRow, Experiment, ExperimentStatus, PriceRow
from mindex.domain.decision import Asset
from mindex.services.live import (
    LiveHub,
    LiveRunner,
    LiveSupervisor,
    Message,
    last_stored,
    live_assets,
    rest_history,
    store_bars,
)
from mindex.services.runner import (
    LIVE_FIRST_DAY,
    DataUnavailableError,
    ExperimentRunner,
    InProcessQueue,
    live_market,
    live_since,
)
from test_runner import (  # fixtures and helpers shared with the runner tests
    CONFIG,
    FakeChat,
    ListQueue,
    _record,  # pyright: ignore[reportPrivateUsage]
    _status,  # pyright: ignore[reportPrivateUsage]
    api,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    fake_clients,
    jobs,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    researcher,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    sessions,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    viewer,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)

pytestmark = pytest.mark.db

START = date(2026, 11, 10)  # first decision day; the warm-up reaches back to 10 October
TODAY = date(2026, 11, 20)  # the bar that is open when most tests begin
LIVE_CONFIG: dict[str, Any] = {
    **CONFIG,
    "name": "Canlı test",
    "mode": "live",
    "startDate": START.isoformat(),
    "endDate": None,
    "agentIds": ["equal-weight", "ma-cross", "llm-momentum", "llm-risk-averse"],
}
BTC, ETH = Asset.BTC, Asset.ETH


def close_of(asset: Asset, day: date) -> float:
    i = (day - LIVE_FIRST_DAY).days
    return round(100.0 * 1.01**i if asset is BTC else 50.0 + 10.0 * math.sin(i / 3), 6)


def bar(asset: Asset, day: date, *, closed: bool = True, close: float | None = None) -> Kline:
    c = close_of(asset, day) if close is None else close
    o = round(close_of(asset, day) * 0.995, 6)
    return Kline(asset, to_ms(day), o, max(o, c) * 1.01, min(o, c) * 0.99, c, 1000.0, closed)


def frame(asset: Asset, day: date, *, closed: bool = True, close: float | None = None) -> str:
    b = bar(asset, day, closed=closed, close=close)
    k = {
        "t": b.open_ms,
        "s": f"{asset}USDT",
        "i": "1d",
        "o": repr(b.open),
        "h": repr(b.high),
        "l": repr(b.low),
        "c": repr(b.close),
        "v": repr(b.volume),
        "x": closed,
    }
    return json.dumps({"stream": "x", "data": {"e": "kline", "k": k}})


def closes(day: date) -> list[str]:
    """Both assets' closing frames of `day`."""
    return [frame(BTC, day), frame(ETH, day)]


def opens(day: date, close: float | None = None) -> list[str]:
    return [frame(BTC, day, closed=False, close=close), frame(ETH, day, closed=False, close=close)]


Step = str | BaseException | Callable[[], object]


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class Feed:
    """A fake Binance. Each connection plays its script (a frame, an exception to raise, or a
    callable to run); a connection `OSError` is a refused handshake. When everything has been
    played the runner is told to stop, as on a process shutdown."""

    def __init__(self, *connections: Sequence[Step] | OSError) -> None:
        self.connections = list(connections)
        self.clock = Clock()
        self.stop = threading.Event()
        self.history_calls: list[tuple[Asset, date, date]] = []
        self.rest_down = False
        self.script: list[Step] = []

    def recv(self, timeout: float) -> str:
        while self.script:
            step = self.script.pop(0)
            if isinstance(step, BaseException):
                raise step
            if isinstance(step, str):
                return step
            step()
        if not self.connections:
            self.stop.set()
        self.clock.now += timeout
        raise TimeoutError

    def close(self) -> None:
        self.script = []

    def then(self, script: Sequence[Step]) -> None:
        """One more connection (for scripts that refer to the feed itself)."""
        self.connections.append(script)

    def connect(self, url: str) -> "Feed":
        if not self.connections:
            self.stop.set()
            raise OSError("no network")
        script = self.connections.pop(0)
        if isinstance(script, OSError):
            raise script
        self.script = list(script)
        return self

    def history(self, asset: Asset, since_ms: int, until_ms: int) -> list[Kline]:
        if self.rest_down:
            raise OSError("REST down")
        days: list[date] = []
        day = LIVE_FIRST_DAY + timedelta(days=(since_ms - to_ms(LIVE_FIRST_DAY)) // DAY_MS)
        while to_ms(day) < until_ms:
            days.append(day)
            day += timedelta(days=1)
        if days:
            self.history_calls.append((asset, days[0], days[-1]))
        return [bar(asset, d) for d in days]

    def streams(self, assets: Sequence[Asset], last_closed: Mapping[Asset, int]) -> KlineStream:
        return KlineStream(
            self.connect,
            self.history,
            assets,
            last_closed,
            sleep=self.clock.sleep,
            clock=self.clock,
            rng=random.Random(3),  # noqa: S311 (jitter)
        )

    def wait(self, seconds: float) -> Callable[[], None]:
        return lambda: self.clock.sleep(seconds)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """No snapshot directory at all: live mode must not need one."""
    from pydantic import SecretStr

    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        jwt_secret=SecretStr("x" * 64),
        llm_model="fake-model",
        snapshot_dir=tmp_path / "yok",
    )


@pytest.fixture
def hub() -> LiveHub:
    return LiveHub()


def create(client: TestClient, headers: dict[str, str], **over: Any) -> uuid.UUID:
    res = client.post("/api/experiments", json={**LIVE_CONFIG, **over}, headers=headers)
    assert res.status_code == 201, res.text
    started = client.post(f"/api/experiments/{res.json()['id']}/start", headers=headers)
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "queued"
    assert started.json()["live"] == {"stream": "connecting", "llmDown": False}
    return uuid.UUID(res.json()["id"])


def play(
    exp_id: uuid.UUID,
    feed: Feed,
    make_sessions: Callable[[], Session],
    config: Settings,
    live_hub: LiveHub | None = None,
    chat: Callable[[Experiment], FakeChat] | None = None,
) -> None:
    """One process lifetime: run the live experiment until the feed has been played."""
    runner = ExperimentRunner(make_sessions, config, chat or fake_clients())
    LiveRunner(runner, live_hub or LiveHub(), feed.streams, stop=feed.stop, clock=feed.clock).run(
        exp_id
    )


def decision_days(db: Session, exp_id: uuid.UUID) -> list[date]:
    return sorted({d[1] for d in _record(db, exp_id)["decisions"]})


def days(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


@pytest.fixture
def straight(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
) -> dict[str, Any]:
    """The record of an undisturbed run that saw 20 and 21 November close. Its stored bars
    are removed again (`prices` is shared by every live experiment), so the test's own run
    has to get every bar from its own feed."""
    exp_id = create(api, researcher)
    feed = Feed([*opens(TODAY), *closes(TODAY), *closes(TODAY + timedelta(days=1))])
    play(exp_id, feed, sessions, settings)
    record = _record(db_session, exp_id)
    assert record["last_day"] == TODAY + timedelta(days=1)
    db_session.execute(delete(PriceRow))
    db_session.commit()
    return record


# ---------------------------------------------------------------- the day loop


def test_decides_on_closed_bars_only_and_settles_when_the_next_bar_closes(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
    hub: LiveHub,
) -> None:
    exp_id = create(api, researcher)
    yesterday = TODAY - timedelta(days=1)

    # Only the open bar arrives: the warm-up and every closed day come from REST, in order.
    feed = Feed(opens(TODAY))
    play(exp_id, feed, sessions, settings, hub)
    assert _status(db_session, exp_id) is ExperimentStatus.RUNNING  # open-ended: never completes
    assert set(feed.history_calls) == {(a, live_since(START), yesterday) for a in (BTC, ETH)}
    stored = db_session.scalar(select(func.max(PriceRow.day)))
    assert stored == yesterday  # the open bar is never stored
    # Decision day t is settled at the close of t+1: the last closed day is still undecided.
    assert decision_days(db_session, exp_id) == days(START, yesterday - timedelta(days=1))
    assert _record(db_session, exp_id)["last_day"] == yesterday

    # The open bar closes: now yesterday's decision is filled at today's open and settled.
    play(exp_id, Feed([*opens(TODAY), *closes(TODAY)]), sessions, settings, hub)
    rec = _record(db_session, exp_id)
    assert decision_days(db_session, exp_id) == days(START, yesterday)
    assert rec["last_day"] == TODAY
    assert rec["trades"], "the agents trade"
    for _slug, decided, asset, side, _qty, price, fee, executed_at in rec["trades"]:
        filled = decided + timedelta(days=1)
        assert executed_at.date() == filled <= TODAY
        slipped = bar(Asset(asset), filled).open * (1.0005 if side == "buy" else 0.9995)
        assert float(price) == pytest.approx(slipped)  # the open of t+1, with the cost model
        assert fee > 0  # commission charged


def test_an_open_bar_never_reaches_an_agent(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
    straight: dict[str, Any],
) -> None:
    """Look-ahead: wild prices on the bars that are still open change nothing that is decided,
    filled or stored; the run is bit for bit the undisturbed one."""
    exp_id = create(api, researcher)
    tomorrow = TODAY + timedelta(days=1)
    feed = Feed(
        [
            *opens(TODAY, close=1e6),
            *opens(TODAY, close=0.01),
            *closes(TODAY),
            *opens(tomorrow, close=1e6),
            *closes(tomorrow),
            *opens(tomorrow + timedelta(days=1), close=5e5),
        ]
    )
    play(exp_id, feed, sessions, settings)
    assert _record(db_session, exp_id) == straight
    seen = db_session.scalar(select(func.max(PriceRow.high)))
    assert seen is not None
    assert float(seen) < 1e5


def test_restart_resumes_from_the_checkpoint(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
    straight: dict[str, Any],
) -> None:
    exp_id = create(api, researcher)
    play(exp_id, Feed([*opens(TODAY), *closes(TODAY)]), sessions, settings)
    first = _record(db_session, exp_id)
    assert first["last_day"] == TODAY
    # The process was down while 21 November closed; the next one catches up from REST.
    late = Feed(opens(TODAY + timedelta(days=2)))
    play(exp_id, late, sessions, settings)
    assert late.history_calls == [
        (a, TODAY + timedelta(days=1), TODAY + timedelta(days=1)) for a in (BTC, ETH)
    ]
    assert _record(db_session, exp_id) == straight
    assert _status(db_session, exp_id) is ExperimentStatus.RUNNING


def test_a_start_day_in_the_future_waits_without_deciding(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
) -> None:
    exp_id = create(api, researcher, startDate=TODAY.isoformat())
    play(exp_id, Feed(opens(TODAY)), sessions, settings)
    assert _status(db_session, exp_id) is ExperimentStatus.RUNNING
    assert decision_days(db_session, exp_id) == []
    timeline = api.get(f"/api/experiments/{exp_id}/timeline", headers=researcher)
    assert timeline.status_code == 200
    assert timeline.json()["days"] == []
    play(exp_id, Feed([*closes(TODAY), *closes(TODAY + timedelta(days=1))]), sessions, settings)
    assert decision_days(db_session, exp_id) == [TODAY]


# ---------------------------------------------------------------- sealed test set


def test_live_mode_reads_no_snapshot_and_cannot_store_snapshot_days(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def sealed(*_: object, **__: object) -> None:
        raise AssertionError("live mode read a snapshot file")

    monkeypatch.setattr("mindex.services.runner.load_split", sealed)
    assert not settings.snapshot_dir.exists()
    exp_id = create(api, researcher)
    play(exp_id, Feed([*opens(TODAY), *closes(TODAY)]), sessions, settings)
    assert decision_days(db_session, exp_id)[-1] == TODAY - timedelta(days=1)
    assert api.get(f"/api/experiments/{exp_id}/timeline", headers=researcher).status_code == 200
    assert api.get(f"/api/experiments/{exp_id}/report", headers=researcher).status_code == 200

    test_window = SPLITS[Split.TEST]
    first_stored = db_session.scalar(select(func.min(PriceRow.day)))
    assert first_stored is not None
    assert first_stored > test_window.end
    for day in (test_window.start, test_window.end, date(2025, 10, 1)):
        with pytest.raises(SealedTestSetError):
            store_bars(db_session, [bar(BTC, day)])
    assert test_window.end + timedelta(days=1) == LIVE_FIRST_DAY
    # However early the experiment starts, the warm-up never reaches into the test window.
    assert live_since(LIVE_FIRST_DAY) == LIVE_FIRST_DAY
    assert live_since(START) == START - timedelta(days=31)


def test_a_live_period_inside_the_test_window_is_refused(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
) -> None:
    body = {**LIVE_CONFIG, "startDate": "2026-09-30"}
    res = api.post("/api/experiments", json=body, headers=researcher)
    assert res.status_code == 422
    assert "startDate" in res.json()["fields"]


def test_only_closed_bars_are_stored_and_a_hole_is_refused(db_session: Session) -> None:
    with pytest.raises(ValueError, match="closed"):
        store_bars(db_session, [bar(BTC, TODAY, closed=False)])
    store_bars(db_session, [bar(BTC, d) for d in days(START - timedelta(days=31), TODAY)])
    store_bars(db_session, [bar(BTC, TODAY, close=1.0)])  # a duplicate changes nothing
    market, first = live_market(db_session, START, None, ["BTC"])
    assert market.days[first] == START
    assert market.bars[BTC][-1].close == close_of(BTC, TODAY)
    assert market.fear_greed[-1] is None  # not part of the stream
    assert live_market(db_session, START, START + timedelta(days=3), ["BTC"])[0].days[-1] == (
        START + timedelta(days=3)
    )
    with pytest.raises(DataUnavailableError, match="every asset"):
        live_market(db_session, START, None, ["BTC", "ETH"])
    db_session.query(PriceRow).filter(PriceRow.day == START).delete()
    with pytest.raises(DataUnavailableError, match="hole"):
        live_market(db_session, START, None, ["BTC"])


def test_last_stored_and_the_rest_history_adapter(db_session: Session) -> None:
    since = live_since(START)
    assert last_stored(db_session, [BTC, ETH], since) == {
        a: to_ms(since) - DAY_MS for a in (BTC, ETH)
    }
    store_bars(db_session, [bar(BTC, since), bar(BTC, since + timedelta(days=1))])
    assert last_stored(db_session, [BTC, ETH], since)[BTC] == to_ms(since) + DAY_MS

    class Rest:
        def fetch_ohlcv(self, symbol: str, since: int, limit: int) -> list[list[float]]:
            assert symbol == "BTC/USDT"
            # Binance also returns the candle that is still open; the adapter must not.
            return [[float(since + i * DAY_MS), 1.0, 2.0, 0.5, 1.5, 10.0] for i in range(5)]

    got = rest_history(Rest())(BTC, to_ms(START), to_ms(START) + 2 * DAY_MS)
    assert [(k.open_ms, k.closed) for k in got] == [
        (to_ms(START), True),
        (to_ms(START) + DAY_MS, True),
    ]


# ---------------------------------------------------------------- failures (docs/03, flow 3)


def test_stream_down_bars_closed_meanwhile_are_decided_in_order(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
    hub: LiveHub,
    straight: dict[str, Any],
) -> None:
    exp_id = create(api, researcher)
    feed = Feed(
        [*opens(TODAY), ConnectionResetError("reset")],
        OSError("refused"),
        OSError("refused"),
        # Back two days later: 20 and 21 November closed while the stream was away.
        opens(TODAY + timedelta(days=2)),
    )
    seen: list[Message] = []
    hub.subscribe(exp_id, None, seen.append)
    play(exp_id, feed, sessions, settings, hub)
    assert _record(db_session, exp_id) == straight
    assert [m["stream"] for m in seen if m["type"] == "status"] == [
        "connecting",
        "connected",
        "reconnecting",
        "connected",
    ]
    assert [m["day"] for m in seen if m["type"] == "day"] == [
        (TODAY - timedelta(days=1)).isoformat(),
        (TODAY + timedelta(days=1)).isoformat(),
    ]
    got = api.get(f"/api/experiments/{exp_id}", headers=researcher).json()
    assert (got["status"], got["live"]) == ("running", {"stream": "connected", "llmDown": False})


def test_stream_down_for_five_minutes_is_degraded_but_keeps_running(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
) -> None:
    exp_id = create(api, researcher)
    play(exp_id, Feed(*[OSError("refused")] * 16), sessions, settings)
    got = api.get(f"/api/experiments/{exp_id}", headers=researcher).json()
    assert (got["status"], got["error"]) == ("running", None)
    assert got["live"] == {"stream": "degraded", "llmDown": False}
    assert decision_days(db_session, exp_id) == []  # nothing is invented without data

    play(exp_id, Feed([*opens(TODAY)]), sessions, settings)  # the network is back
    got = api.get(f"/api/experiments/{exp_id}", headers=researcher).json()
    assert got["live"]["stream"] == "connected"
    assert decision_days(db_session, exp_id)[-1] == TODAY - timedelta(days=2)


def test_gap_fill_failure_holds_every_newer_bar_back(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
) -> None:
    exp_id = create(api, researcher)
    feed = Feed([*opens(TODAY), *closes(TODAY)])
    feed.rest_down = True
    play(exp_id, feed, sessions, settings)
    assert db_session.scalar(select(func.count()).select_from(PriceRow)) == 0
    assert decision_days(db_session, exp_id) == []
    assert _status(db_session, exp_id) is ExperimentStatus.RUNNING


def test_stale_stream_reconnects_and_no_day_is_lost(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
    hub: LiveHub,
    straight: dict[str, Any],
) -> None:
    """Stale data: the socket stays open but nothing arrives for 30 s. The link is dropped
    and replaced; late copies of bars that already closed are ignored."""
    exp_id = create(api, researcher)
    feed = Feed(
        [*opens(TODAY), *closes(TODAY)],  # then silence
        [
            *closes(TODAY),  # replayed, already closed: dropped
            frame(BTC, TODAY, closed=False, close=1.0),  # stale update of a closed bar
            *closes(TODAY + timedelta(days=1)),
        ],
    )
    seen: list[Message] = []
    hub.subscribe(exp_id, None, seen.append)
    play(exp_id, feed, sessions, settings, hub)
    assert [m["stream"] for m in seen if m["type"] == "status"][-3:] == [
        "connected",
        "reconnecting",
        "connected",
    ]
    assert feed.clock.now >= 30.0
    assert _record(db_session, exp_id) == straight


class Outage:
    """An LLM server that is unreachable while `down` is set."""

    def __init__(self) -> None:
        self.down = False
        self.calls_while_down = 0

    def client(self, exp: Experiment) -> FakeChat:
        outage = self

        class Chat(FakeChat):
            def complete(self, messages: list[dict[str, str]], *, schema: Mapping[str, Any]) -> str:
                if outage.down:
                    outage.calls_while_down += 1
                    raise LLMUnavailableError("connection refused")
                return super().complete(messages, schema=schema)

        return Chat()


def test_llm_down_rolls_the_day_back_and_retries_while_running(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
    hub: LiveHub,
    straight: dict[str, Any],
) -> None:
    exp_id = create(api, researcher)
    llm = Outage()
    during: dict[str, Any] = {}

    def inspect() -> None:
        during["api"] = api.get(f"/api/experiments/{exp_id}", headers=researcher).json()
        during["days"] = decision_days(db_session, exp_id)

    feed = Feed()
    feed.then(
        [
            *opens(TODAY),
            lambda: setattr(llm, "down", True),
            *closes(TODAY),  # the LLM is down when 19 November is to be decided
            inspect,
            feed.wait(30),
            *opens(TODAY + timedelta(days=1)),  # half a minute later: not retried yet
            lambda: during.setdefault("early_calls", llm.calls_while_down),
            lambda: setattr(llm, "down", False),
            feed.wait(31),
            *opens(TODAY + timedelta(days=1)),  # a minute after the failure: retried
            *closes(TODAY + timedelta(days=1)),
        ]
    )
    seen: list[Message] = []
    hub.subscribe(exp_id, None, seen.append)
    play(exp_id, feed, sessions, settings, hub, llm.client)

    assert during["api"]["status"] == "running"  # not failed: live keeps going
    assert during["api"]["live"] == {"stream": "connected", "llmDown": True}
    # The whole day was rolled back: not even the rule agents' decisions were written.
    assert during["days"][-1] == TODAY - timedelta(days=2)
    assert during["early_calls"] == llm.calls_while_down == 1
    assert [m["llmDown"] for m in seen if m["type"] == "status"][-2:] == [True, False]
    # Decided late, on the same closed bars: identical to the run without an outage.
    assert _record(db_session, exp_id) == straight
    got = api.get(f"/api/experiments/{exp_id}", headers=researcher).json()
    assert got["live"] == {"stream": "connected", "llmDown": False}


def test_any_other_error_fails_the_experiment_and_it_can_be_restarted(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
    jobs: ListQueue,  # noqa: F811
    straight: dict[str, Any],
) -> None:
    exp_id = create(api, researcher)

    def broken(exp: Experiment) -> FakeChat:
        raise RuntimeError("model file missing")

    play(exp_id, Feed(opens(TODAY)), sessions, settings, chat=broken)
    got = api.get(f"/api/experiments/{exp_id}", headers=researcher).json()
    assert got["status"] == "failed"
    assert "model file missing" in got["error"]
    assert got["live"] is None
    assert api.post(f"/api/experiments/{exp_id}/start", headers=researcher).status_code == 200
    feed = Feed([*opens(TODAY), *closes(TODAY), *closes(TODAY + timedelta(days=1))])
    play(jobs.jobs[-1], feed, sessions, settings)
    assert _record(db_session, exp_id) == straight


# ---------------------------------------------------------------- start / stop (API)


def test_stop_ends_a_live_experiment_and_its_runner(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    viewer: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
) -> None:
    exp_id = create(api, researcher)
    url = f"/api/experiments/{exp_id}/stop"
    assert api.post(url).status_code == 401
    assert api.post(url, headers=viewer).status_code == 403
    stopped: dict[str, Any] = {}
    feed = Feed()
    feed.then(
        [
            *opens(TODAY),
            lambda: stopped.update(api.post(url, headers=researcher).json()),
            feed.wait(2),
            *closes(TODAY),  # arrives after the stop: must not be traded
            *closes(TODAY + timedelta(days=1)),
        ]
    )
    play(exp_id, feed, sessions, settings)
    assert (stopped["status"], stopped["live"]) == ("completed", None)
    assert _status(db_session, exp_id) is ExperimentStatus.COMPLETED
    assert decision_days(db_session, exp_id)[-1] == TODAY - timedelta(days=2)
    assert api.get(f"/api/experiments/{exp_id}/report", headers=viewer).status_code == 200

    again = api.post(url, headers=researcher)
    assert again.status_code == 409
    assert again.json() == {"detail": '"completed" durumundaki deney durdurulamaz.'}
    assert api.post(f"/api/experiments/{exp_id}/start", headers=researcher).status_code == 409
    assert api.post("/api/experiments/yok/stop", headers=researcher).status_code == 404


def test_only_live_experiments_can_be_stopped(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    db_session: Session,
) -> None:
    replay = api.post("/api/experiments", json=CONFIG, headers=researcher).json()
    res = api.post(f"/api/experiments/{replay['id']}/stop", headers=researcher)
    assert res.status_code == 409
    assert "canlı" in res.json()["detail"]
    draft = api.post("/api/experiments", json=LIVE_CONFIG, headers=researcher).json()
    assert draft["live"] is None
    assert api.post(f"/api/experiments/{draft['id']}/stop", headers=researcher).status_code == 409

    other = User_other(api, db_session)
    exp_id = create(api, researcher)
    assert api.post(f"/api/experiments/{exp_id}/stop", headers=other).status_code == 403


def User_other(client: TestClient, db: Session) -> dict[str, str]:  # noqa: N802
    from mindex.db.models import UserRole
    from test_runner import _login  # pyright: ignore[reportPrivateUsage]

    return _login(client, db, "baska@mindex.dev", UserRole.RESEARCHER)


def test_live_results_are_served_from_the_stored_bars(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    viewer: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
) -> None:
    # ETH only: BTC is still stored, for the report's benchmark.
    exp_id = create(api, researcher, assets=["ETH"], agentIds=["equal-weight", "ma-cross"])
    exp = db_session.get(Experiment, exp_id)
    assert exp is not None
    assert live_assets(exp) == [BTC, ETH]
    play(exp_id, Feed([*opens(TODAY), *closes(TODAY)]), sessions, settings)
    db_session.expire_all()  # the test's session still holds the row from before the run

    timeline = api.get(f"/api/experiments/{exp_id}/timeline", headers=viewer).json()
    assert timeline["days"] == [d.isoformat() for d in days(START, TODAY)]
    assert list(timeline["candles"]) == ["ETH"]
    last = timeline["candles"]["ETH"][-1]
    assert (last["time"], last["close"]) == (TODAY.isoformat(), close_of(ETH, TODAY))
    assert {t["agentId"] for t in timeline["trades"]} <= {"equal-weight", "ma-cross"}
    assert timeline["trades"]

    res = api.get(f"/api/experiments/{exp_id}/report", headers=viewer)
    assert res.status_code == 200, res.text
    report = res.json()
    assert report["benchmark"]["agentId"] == "buy-hold-btc"
    growth = close_of(BTC, TODAY) / (bar(BTC, START + timedelta(days=1)).open * 1.0005)
    assert report["benchmark"]["totalReturn"] == pytest.approx(growth * 0.999 - 1, abs=2e-3)
    detail = api.get(f"/api/experiments/{exp_id}/agents/ma-cross", headers=viewer)
    assert detail.status_code == 200


# ---------------------------------------------------------------- broadcast


def test_ticks_carry_live_prices_and_equity_at_most_four_a_second(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
    hub: LiveHub,
) -> None:
    exp_id = create(api, researcher)
    feed = Feed()
    burst = [frame(BTC, TODAY, closed=False, close=200.0 + i) for i in range(10)]
    feed.then([*opens(TODAY), *burst, feed.wait(0.25), *opens(TODAY, close=300.0)])
    seen: list[Message] = []
    hub.subscribe(exp_id, None, seen.append)
    play(exp_id, feed, sessions, settings, hub)
    ticks = [m for m in seen if m["type"] == "tick"]
    assert len(ticks) == 2  # 13 updates within a quarter second -> one tick, then the next
    assert list(ticks[0]["candles"]) == ["BTC"]  # ETH's open bar had not arrived yet
    assert ticks[0]["candles"]["BTC"] == {
        "time": TODAY.isoformat(),
        "open": bar(BTC, TODAY).open,
        "high": bar(BTC, TODAY).high,
        "low": bar(BTC, TODAY).low,
        "close": close_of(BTC, TODAY),
        "volume": 1000.0,
    }
    assert {a: c["close"] for a, c in ticks[1]["candles"].items()} == {
        "BTC": 300.0,
        "ETH": close_of(ETH, TODAY),
    }
    assert [m["seq"] for m in seen] == list(range(1, len(seen) + 1))

    # Equity is the checkpoint's cash and holdings at the open bar's prices.
    rec = _record(db_session, exp_id)
    books = cast(dict[str, Any], rec["checkpoint"])["books"]
    expected = {
        slug: round(
            b["cash"] + dict(b["holdings"]).get("BTC", 0) * 300.0
            + dict(b["holdings"]).get("ETH", 0) * close_of(ETH, TODAY),
            2,
        )
        for slug, b in books.items()
    }  # fmt: skip
    assert {row["agentId"]: row["equity"] for row in ticks[1]["leaderboard"]} == expected
    assert len(expected) == 4


def test_hub_replays_what_a_reconnecting_listener_missed() -> None:
    hub, key = LiveHub(), uuid.uuid4()
    assert hub.subscribe(key, None, lambda m: None)[0] == []
    hub.publish(key, {"type": "status", "stream": "connected"})
    for price in (1.0, 2.0, 3.0):
        hub.publish(key, {"type": "tick", "candles": {"BTC": price}})
    hub.publish(key, {"type": "day", "day": "2026-11-20"})

    got: list[Message] = []
    first, unsubscribe = hub.subscribe(key, None, got.append)
    # A new listener gets the current picture: the newest status and the newest tick.
    assert [(m["type"], m["seq"]) for m in first] == [("status", 1), ("tick", 4)]
    hub.publish(key, {"type": "tick", "candles": {"BTC": 4.0}})
    assert [m["seq"] for m in got] == [6]
    unsubscribe()
    hub.publish(key, {"type": "tick", "candles": {"BTC": 5.0}})
    assert [m["seq"] for m in got] == [6]

    # A returning listener gets everything after the last message it saw, in order.
    assert [m["seq"] for m in hub.subscribe(key, 3, got.append)[0]] == [4, 5, 6, 7]
    assert hub.subscribe(key, 7, got.append)[0] == []
    # A number from before a server restart (ahead of this hub) means "start over".
    assert [m["type"] for m in hub.subscribe(key, 500, got.append)[0]] == ["status", "tick"]
    assert hub.subscribe(uuid.uuid4(), None, got.append)[0] == []  # experiments are separate
    hub.forget(key)
    assert hub.subscribe(key, None, got.append)[0] == []
    assert hub.publish(key, {"type": "day", "day": None})["seq"] == 8  # numbers keep growing


def test_websocket_pushes_the_feed_to_signed_in_users(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    viewer: dict[str, str],  # noqa: F811
) -> None:
    exp_id = create(api, researcher)
    hub = cast(LiveHub, cast(FastAPI, api.app).state.live_hub)
    token = viewer["Authorization"].removeprefix("Bearer ")
    url = f"/api/ws/experiments/{exp_id}"
    hub.publish(exp_id, {"type": "status", "stream": "connected", "llmDown": False})
    hub.publish(exp_id, {"type": "tick", "candles": {"BTC": 1.0}, "leaderboard": []})

    with api.websocket_connect(url) as ws:
        ws.send_json({"token": token})
        assert [ws.receive_json()["type"] for _ in range(2)] == ["status", "tick"]  # the picture
        hub.publish(exp_id, {"type": "day", "day": "2026-11-20"})
        assert ws.receive_json() == {"type": "day", "day": "2026-11-20", "seq": 3}
    hub.publish(exp_id, {"type": "tick", "candles": {"BTC": 2.0}, "leaderboard": []})  # missed

    with api.websocket_connect(url) as ws:  # the browser reconnects with the last seq it saw
        ws.send_json({"token": token, "after": 3})
        assert ws.receive_json()["candles"] == {"BTC": 2.0}


@pytest.mark.parametrize(
    ("hello", "path", "code"),
    [
        ({}, None, 4401),
        ({"token": "not-a-jwt"}, None, 4401),
        ({"token": 7}, None, 4401),
        ("just text", None, 4401),
        (None, "/api/ws/experiments/not-a-uuid", 4404),
        (None, f"/api/ws/experiments/{uuid.uuid4()}", 4404),
    ],
)
def test_websocket_refuses_strangers_and_unknown_experiments(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    hello: Any,
    path: str | None,
    code: int,
) -> None:
    exp_id = create(api, researcher)
    token = researcher["Authorization"].removeprefix("Bearer ")
    with api.websocket_connect(path or f"/api/ws/experiments/{exp_id}") as ws:
        ws.send_json({"token": token} if hello is None else hello)
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == code


# ---------------------------------------------------------------- wiring


def test_supervisor_gives_live_experiments_their_own_thread(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
) -> None:
    live_id = create(api, researcher)
    ran: list[tuple[str, uuid.UUID, str]] = []
    released = threading.Event()

    class Replay(ExperimentRunner):
        def __call__(self, experiment_id: uuid.UUID) -> None:
            ran.append(("replay", experiment_id, threading.current_thread().name))

    class Live(LiveRunner):
        def run(self, experiment_id: uuid.UUID) -> None:
            ran.append(("live", experiment_id, threading.current_thread().name))
            released.wait(5)

    replay = Replay(sessions, settings, fake_clients())
    work = LiveSupervisor(replay, Live(replay, LiveHub(), Feed().streams))
    other = uuid.uuid4()  # unknown (deleted meanwhile): the replay runner ignores it itself
    work(live_id)  # returns although the live run is still going
    work(other)
    released.set()
    work.close(timeout=5)
    assert work.live.stop.is_set()
    assert sorted(ran) == [
        ("live", live_id, f"mindex-live-{live_id}"),
        ("replay", other, threading.current_thread().name),
    ]


def test_server_app_resumes_live_experiments_on_startup(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    exp_id = create(api, researcher)
    play(exp_id, Feed(opens(TODAY)), sessions, settings)  # "the process stopped here"
    feed = Feed([*opens(TODAY), *closes(TODAY)])

    def runner(s: Callable[[], Session], st: Settings) -> ExperimentRunner:
        return ExperimentRunner(s, st, fake_clients())

    def live_runner(replay: ExperimentRunner, hub: LiveHub, _: object) -> LiveRunner:
        return LiveRunner(replay, hub, feed.streams, stop=feed.stop, clock=feed.clock)

    monkeypatch.setattr("mindex.api.app.get_sessionmaker", lambda: sessions)
    monkeypatch.setattr("mindex.api.app.get_settings", lambda: settings)
    monkeypatch.setattr("mindex.api.app.ExperimentRunner", runner)
    monkeypatch.setattr("mindex.api.app.LiveRunner", live_runner)
    app = create_server_app()
    with TestClient(app):
        cast(InProcessQueue, app.state.job_queue).join()
        assert feed.stop.wait(20)  # the live thread played the whole feed
    assert decision_days(db_session, exp_id)[-1] == TODAY - timedelta(days=1)
    assert _status(db_session, exp_id) is ExperimentStatus.RUNNING  # resumed by the next start


def test_decisions_are_never_dated_on_an_open_day(
    api: TestClient,  # noqa: F811
    researcher: dict[str, str],  # noqa: F811
    sessions: Callable[[], Session],  # noqa: F811
    settings: Settings,
    db_session: Session,
) -> None:
    exp_id = create(api, researcher)
    play(exp_id, Feed([*opens(TODAY), *closes(TODAY), *opens(TODAY + timedelta(days=1))]),
         sessions, settings)  # fmt: skip
    newest = db_session.scalar(select(func.max(DecisionRow.day)))
    stored = db_session.scalar(select(func.max(PriceRow.day)))
    assert (newest, stored) == (TODAY - timedelta(days=1), TODAY)
