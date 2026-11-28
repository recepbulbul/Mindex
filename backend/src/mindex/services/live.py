"""Live paper trading (F4): the Binance stream feeds the experiment runner. No real orders.

One thread per live experiment (`LiveRunner.run`):

1. Closed daily bars from the stream (`mindex.data.stream`, which reconnects and fills gaps
   from REST) are stored in `prices`. Only days after the snapshots' range can be stored, so
   the sealed test set cannot enter and no snapshot file is read in live mode.
2. Whenever a day has closed for every asset, `ExperimentRunner.advance` continues from the
   checkpoint with the simulator, cost model and day transaction of a replay. A decision on
   day `t` sees bars up to the close of `t`, is filled at the open of `t+1` and is settled
   (and written) once `t+1` has closed: an agent never sees a bar that is still open. A
   restarted process resumes from the checkpoint and the stored bars.
3. Updates of the bar that is still open only reprice the portfolios for the screen: they
   are published to `LiveHub` (at most four times a second) and never shown to an agent.

Failures (docs/03-flows.md): a lost stream is the stream's business (backoff, gap fill,
`degraded` after five minutes) and only changes the status shown; an unreachable LLM rolls
the day back and retries it every minute while the experiment stays `running`; anything else
marks the experiment `failed`, from where it can be started again.
"""

import json
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, cast

import structlog
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from mindex import telemetry
from mindex.agents.llm import LLMUnavailableError
from mindex.config import Settings
from mindex.data.sources import DAY_MS, OhlcvSource, fetch_daily_candles, from_ms, to_ms
from mindex.data.splits import SealedTestSetError
from mindex.data.stream import (
    Kline,
    KlineStream,
    StatusChange,
    websocket_connector,
)
from mindex.db.models import Experiment, ExperimentMode, PriceRow
from mindex.domain.decision import Asset
from mindex.services.runner import (
    ACTIVE,
    LIVE_FIRST_DAY,
    ExperimentRunner,
    UnsupportedExperimentError,
    agent_rows,
    live_since,
    runnable_errors,
)
from mindex.sim.engine import SimState

LIVE = "live"  # `config` key: what the live screen shows besides the experiment's status
TICKS_PER_SECOND = 4  # docs/03: the browser gets at most four ticks a second
LLM_RETRY_SECONDS = 60.0
STATUS_CHECK_SECONDS = 1.0  # how soon a stop request is noticed
BACKLOG = 1000  # messages kept per experiment for browsers that reconnect

log = structlog.get_logger(__name__)

Message = dict[str, Any]
StreamFactory = Callable[[Sequence[Asset], Mapping[Asset, int]], KlineStream]


# ---------------------------------------------------------------- stored bars


def store_bars(session: Session, bars: Sequence[Kline]) -> None:
    """Write closed bars to `prices` (idempotent). A day inside the snapshots' range, which
    includes the sealed test window, is refused whatever sent it."""
    for bar in bars:
        day = from_ms(bar.open_ms)
        if day < LIVE_FIRST_DAY:
            raise SealedTestSetError(f"live mode never stores {day}: it is snapshot data")
        if not bar.closed:
            raise ValueError("only closed bars are stored")
        session.execute(
            insert(PriceRow)
            .values(
                asset=str(bar.asset),
                day=day,
                open=Decimal(repr(bar.open)),
                high=Decimal(repr(bar.high)),
                low=Decimal(repr(bar.low)),
                close=Decimal(repr(bar.close)),
                volume=Decimal(repr(bar.volume)),
            )
            .on_conflict_do_nothing()
        )


def last_stored(session: Session, assets: Sequence[Asset], since: date) -> dict[Asset, int]:
    """Per asset, the opening time of its newest stored bar from `since` on; the day before
    `since` when there is none, so the stream starts by fetching the warm-up."""
    rows = session.execute(
        select(PriceRow.asset, func.max(PriceRow.day))
        .where(PriceRow.asset.in_([str(a) for a in assets]), PriceRow.day >= since)
        .group_by(PriceRow.asset)
    )
    newest = {asset: day for asset, day in rows}
    return {a: to_ms(newest[str(a)]) if str(a) in newest else to_ms(since) - DAY_MS for a in assets}


def rest_history(source: OhlcvSource) -> Callable[[Asset, int, int], list[Kline]]:
    """The stream's gap filler on Binance's REST candles (`since_ms <= open < until_ms`)."""

    def history(asset: Asset, since_ms: int, until_ms: int) -> list[Kline]:
        candles = fetch_daily_candles(source, asset, from_ms(since_ms), from_ms(until_ms - DAY_MS))
        return [
            Kline(asset, to_ms(c.day), c.open, c.high, c.low, c.close, c.volume, closed=True)
            for c in candles
        ]

    return history


def binance_streams(settings: Settings) -> StreamFactory:
    """The production stream: Binance's public WebSocket, gaps filled over ccxt REST."""

    def make(assets: Sequence[Asset], last_closed: Mapping[Asset, int]) -> KlineStream:
        from mindex.data.sources import CcxtSpot  # ccxt is a heavy import

        return KlineStream(
            websocket_connector,
            rest_history(CcxtSpot()),
            assets,
            last_closed,
            base_url=settings.binance_ws_url,
        )

    return make


# ---------------------------------------------------------------- broadcast


class LiveHub:
    """In-process fan-out of live messages to the API's WebSocket clients.

    Each message gets the experiment's next sequence number; the last `BACKLOG` are kept so a
    browser that reconnects with the last number it saw gets what it missed. Redis Streams
    (docs/02-architecture.md) replace this when the worker leaves the API process.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._messages: dict[uuid.UUID, deque[Message]] = {}
        self._seq: dict[uuid.UUID, int] = {}
        self._listeners: dict[uuid.UUID, list[Callable[[Message], None]]] = {}

    def publish(self, experiment_id: uuid.UUID, message: Message) -> Message:
        with self._lock:
            seq = self._seq[experiment_id] = self._seq.get(experiment_id, 0) + 1
            stamped = {**message, "seq": seq}
            self._messages.setdefault(experiment_id, deque(maxlen=BACKLOG)).append(stamped)
            for deliver in self._listeners.get(experiment_id, []):
                deliver(stamped)
        return stamped

    def subscribe(
        self, experiment_id: uuid.UUID, after: int | None, deliver: Callable[[Message], None]
    ) -> tuple[list[Message], Callable[[], None]]:
        """Start delivering new messages to `deliver` (called on the publisher's thread) and
        return what the subscriber should see first, plus the function that unsubscribes.

        With `after` (the last sequence number seen): everything newer that is still kept.
        Without it, or with a number from before a server restart: the current picture, i.e.
        the newest status and the newest tick."""
        with self._lock:
            kept = list(self._messages.get(experiment_id, []))
            if after is not None and after <= self._seq.get(experiment_id, 0):
                first = [m for m in kept if m["seq"] > after]
            else:
                newest = {m["type"]: m for m in kept if m["type"] in ("status", "tick")}
                first = sorted(newest.values(), key=lambda m: m["seq"])
            listeners = self._listeners.setdefault(experiment_id, [])
            listeners.append(deliver)

        def unsubscribe() -> None:
            with self._lock:
                listeners.remove(deliver)

        return first, unsubscribe

    def forget(self, experiment_id: uuid.UUID) -> None:
        """Drop a stopped experiment's backlog (its listeners keep their connection)."""
        with self._lock:
            self._messages.pop(experiment_id, None)


# ---------------------------------------------------------------- runner


def live_assets(exp: Experiment) -> list[Asset]:
    """The experiment's assets plus BTC, the report's benchmark."""
    return sorted({Asset(a) for a in exp.assets} | {Asset.BTC})


def live_status(exp: Experiment) -> dict[str, Any] | None:
    """What the API shows of a live experiment that is queued or running, else None."""
    if exp.mode is not ExperimentMode.LIVE or exp.status not in ACTIVE:
        return None
    stored = cast(dict[str, Any], exp.config.get(LIVE) or {})
    return {"stream": stored.get("stream", "connecting"), "llmDown": stored.get("llmDown", False)}


class LiveRunner:
    """`runner(experiment_id)` trades one live experiment until it is stopped."""

    def __init__(
        self,
        runner: ExperimentRunner,
        hub: LiveHub,
        streams: StreamFactory,
        *,
        stop: threading.Event | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.runner = runner
        self.hub = hub
        self.streams = streams
        self.stop = stop or threading.Event()  # set on shutdown: the experiment stays running
        self.clock = clock

    def run(self, experiment_id: uuid.UUID) -> None:
        with self.runner.claim(experiment_id) as claimed:
            if not claimed:
                log.info("experiment_claimed_elsewhere", experiment_id=str(experiment_id))
                return
            try:
                self._run(experiment_id)
            except Exception as exc:
                self.runner.fail(experiment_id, exc)
            finally:
                self.hub.forget(experiment_id)

    def _run(self, experiment_id: uuid.UUID) -> None:
        with self.runner.sessions() as session:
            exp = session.get(Experiment, experiment_id)
            if exp is None or exp.status not in ACTIVE:
                return
            errors = runnable_errors(
                exp, [ea.agent for ea in agent_rows(exp)], self.runner.settings
            )
            if errors:
                raise UnsupportedExperimentError(errors)
            assets = live_assets(exp)
            last_closed = last_stored(session, assets, live_since(exp.start_date))
        book = _Book(self, experiment_id, last_closed)
        book.status(stream="connecting")
        book.advance()  # days that closed while no process was running
        events = self.streams(assets, last_closed).events()
        try:
            for event in events:
                if self.stop.is_set() or not book.active():
                    return
                if isinstance(event, StatusChange):
                    book.status(stream=str(event.state))
                elif isinstance(event, Kline):
                    book.on_bar(event)
                book.retry_if_due()
        finally:
            events.close()


class _Book:
    """One live experiment's state between stream events."""

    def __init__(
        self,
        live: LiveRunner,
        experiment_id: uuid.UUID,
        last_closed: Mapping[Asset, int],
    ) -> None:
        self.live = live
        self.id = experiment_id
        self.last_closed = dict(last_closed)
        self.prices: dict[Asset, float] = {}  # newest price per asset, open bar or not
        self.open_bars: dict[Asset, Kline] = {}
        self.state: SimState | None = None
        self.shown: dict[str, Any] = {}
        self.retry_at: float | None = None
        self.checked_at = live.clock()
        self.ticked_at: float | None = None
        self.day: date | None = None

    def active(self) -> bool:
        """Still queued or running? Asked at most once a second (a stop request, a delete)."""
        now = self.live.clock()
        if now - self.checked_at < STATUS_CHECK_SECONDS:
            return True
        self.checked_at = now
        with self.live.runner.sessions() as session:
            status = session.scalar(select(Experiment.status).where(Experiment.id == self.id))
        return status in ACTIVE

    def status(self, **changes: Any) -> None:
        """Record and publish what the live screen shows; nothing happens without a change."""
        shown = {"stream": "connecting", "llmDown": False, **self.shown, **changes}
        if shown == self.shown:
            return
        self.shown = shown
        with self.live.runner.sessions() as session:
            exp = session.get(Experiment, self.id)
            if exp is None:
                return
            exp.config = {**exp.config, LIVE: shown}
            session.commit()
        self.live.hub.publish(self.id, {"type": "status", **shown})

    def on_bar(self, bar: Kline) -> None:
        self.prices[bar.asset] = bar.close
        if not bar.closed:
            self.open_bars[bar.asset] = bar
            self.tick()
            return
        self.open_bars.pop(bar.asset, None)
        with self.live.runner.sessions() as session:
            store_bars(session, [bar])
            session.commit()
        self.last_closed[bar.asset] = bar.open_ms
        if len(set(self.last_closed.values())) == 1:  # the day has closed for every asset
            self.advance()

    def advance(self) -> None:
        """Decide and settle every day that can be; an unreachable LLM is retried later."""
        try:
            with telemetry.scope(experiment=str(self.id)):
                self.live.runner.advance(self.id)
        except LLMUnavailableError as exc:
            log.warning("live_llm_unavailable", experiment_id=str(self.id), error=str(exc))
            self.retry_at = self.live.clock() + LLM_RETRY_SECONDS
            self.status(llmDown=True)
            return
        self.retry_at = None
        self.status(llmDown=False)
        with self.live.runner.sessions() as session:
            exp = session.get(Experiment, self.id)
            if exp is None or exp.checkpoint is None:
                return
            self.state = SimState.from_json(json.dumps(exp.checkpoint))
            day = exp.last_checkpoint_day
        if day != self.day:
            self.day = day
            self.live.hub.publish(
                self.id, {"type": "day", "day": None if day is None else str(day)}
            )

    def retry_if_due(self) -> None:
        if self.retry_at is not None and self.live.clock() >= self.retry_at:
            self.advance()

    def tick(self) -> None:
        """Publish the bars that are still open and the portfolios valued at the newest
        prices, throttled. For the screen only: no agent ever reads this."""
        now = self.live.clock()
        if self.ticked_at is not None and now - self.ticked_at < 1 / TICKS_PER_SECOND:
            return
        self.ticked_at = now
        leaderboard: list[dict[str, Any]] = []
        for agent_id, book in (self.state.books if self.state else {}).items():
            held = book.portfolio.holdings
            if all(a in self.prices for a in held):
                equity = book.portfolio.value(self.prices)
                leaderboard.append({"agentId": agent_id, "equity": round(equity, 2)})
        self.live.hub.publish(
            self.id,
            {
                "type": "tick",
                "at": datetime.now(UTC).isoformat(),
                "candles": {
                    str(a): {
                        "time": str(from_ms(b.open_ms)),
                        "open": b.open,
                        "high": b.high,
                        "low": b.low,
                        "close": b.close,
                        "volume": b.volume,
                    }
                    for a, b in self.open_bars.items()
                },
                "leaderboard": leaderboard,
            },
        )


class LiveSupervisor:
    """The job queue's worker: replays run on the queue's thread, one after another; a live
    experiment gets a thread of its own, because it never finishes by itself."""

    def __init__(self, replay: ExperimentRunner, live: LiveRunner) -> None:
        self.replay = replay
        self.live = live
        self.threads: list[threading.Thread] = []

    def __call__(self, experiment_id: uuid.UUID) -> None:
        with self.replay.sessions() as session:
            mode = session.scalar(select(Experiment.mode).where(Experiment.id == experiment_id))
        if mode is not ExperimentMode.LIVE:
            self.replay(experiment_id)
            return
        thread = threading.Thread(
            target=self.live.run, args=(experiment_id,), name=f"mindex-live-{experiment_id}"
        )
        thread.daemon = True
        self.threads.append(thread)
        thread.start()

    def close(self, timeout: float | None = None) -> None:
        """Ask the live threads to stop; their experiments stay `running` and are resumed by
        the next process (`resume_interrupted`)."""
        self.live.stop.set()
        for thread in self.threads:
            thread.join(timeout)
