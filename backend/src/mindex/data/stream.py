"""Binance public kline stream with automatic reconnection (F4, docs/03-flows.md, flow 3).

Market data only: no API key, no orders. `KlineStream.events()` yields every bar update of the
subscribed assets and never ends by itself; when the connection drops it reconnects with
exponential backoff (1, 2, 4 ... 60 s, with jitter), and the subscription is part of the URL,
so every new connection is subscribed again.

Gap policy: a bar that closed while the stream was away is never skipped and never guessed.
Before an update whose bar does not directly follow the last closed bar is passed on, the
missing closed bars are fetched from REST (`History`) and yielded first, in order. If that
fetch fails, or still leaves a hole, the connection is dropped and retried; nothing newer is
yielded until the hole is filled. Updates of a bar that already closed are dropped as stale.

The socket sits behind `Socket` / `Connector`, so all of this is tested without the network;
only `websocket_connector` touches it.
"""

import json
import random
import time
from collections.abc import Callable, Generator, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol, cast

import structlog

from mindex.data.sources import DAY_MS, QUOTE
from mindex.domain.decision import Asset

INTERVAL = "1d"  # the arena decides once a day (docs/02-architecture.md); bars are daily
BINANCE_WS_URL = "wss://stream.binance.com:9443"
BACKOFF_BASE_SECONDS = 1.0
BACKOFF_CAP_SECONDS = 60.0
STALE_SECONDS = 30.0  # an open kline stream updates every ~2 s; silence this long is a dead link
DEGRADED_SECONDS = 300.0  # docs/03: five minutes without a connection
POLL_SECONDS = 1.0

log = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class Kline:
    """One bar update. Only `closed` bars are final; an open bar's fields still change."""

    asset: Asset
    open_ms: int  # the bar's opening time (UTC, milliseconds)
    open: float
    high: float
    low: float
    close: float
    volume: float
    closed: bool


class StreamState(StrEnum):
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    DEGRADED = "degraded"  # no connection for DEGRADED_SECONDS; still retrying


@dataclass(frozen=True, slots=True)
class StatusChange:
    state: StreamState
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class Idle:
    """Nothing arrived for a moment: the consumer's chance to check whether it should stop."""


Event = Kline | StatusChange | Idle


class Socket(Protocol):
    def recv(self, timeout: float) -> str:
        """The next text frame; `TimeoutError` when none arrived in `timeout` seconds. Any
        other exception means the connection is lost."""
        ...

    def close(self) -> None: ...


Connector = Callable[[str], Socket]
# Closed bars of an asset with `since_ms <= open_ms < until_ms`, oldest first (REST).
History = Callable[[Asset, int, int], Sequence[Kline]]


def stream_url(assets: Sequence[Asset], base: str = BINANCE_WS_URL) -> str:
    names = "/".join(f"{a.lower()}{QUOTE.lower()}@kline_{INTERVAL}" for a in assets)
    return f"{base}/stream?streams={names}"


def parse_kline(raw: str) -> Kline | None:
    """A combined-stream kline frame, or None for any other frame (acks, other intervals,
    other quote currencies). Raises `ValueError` for a frame that is not what Binance
    documents."""
    try:
        frame = cast(dict[str, Any], json.loads(raw))
        data = cast(dict[str, Any], frame.get("data", frame))
        if data.get("e") != "kline":
            return None
        k = cast(dict[str, Any], data["k"])
        symbol = str(k["s"])
        if k["i"] != INTERVAL or not symbol.endswith(QUOTE):
            return None
        return Kline(
            Asset(symbol.removesuffix(QUOTE)),
            int(k["t"]),
            float(k["o"]),
            float(k["h"]),
            float(k["l"]),
            float(k["c"]),
            float(k["v"]),
            bool(k["x"]),
        )
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"unexpected kline frame: {exc!r}") from None


class KlineStream:
    def __init__(
        self,
        connect: Connector,
        history: History,
        assets: Sequence[Asset],
        last_closed: Mapping[Asset, int],
        *,
        base_url: str = BINANCE_WS_URL,
        interval_ms: int = DAY_MS,
        stale_seconds: float = STALE_SECONDS,
        degraded_seconds: float = DEGRADED_SECONDS,
        poll_seconds: float = POLL_SECONDS,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        rng: random.Random | None = None,
    ) -> None:
        """`last_closed[asset]` is the opening time of the newest bar the consumer already
        has; everything after it is delivered (from REST first, when it closed earlier)."""
        self.url = stream_url(assets, base_url)
        self._connect = connect
        self._history = history
        self._assets = frozenset(assets)
        self._last_closed = dict(last_closed)
        self._interval_ms = interval_ms
        self._stale_seconds = stale_seconds
        self._degraded_seconds = degraded_seconds
        self._poll_seconds = poll_seconds
        self._sleep = sleep
        self._clock = clock
        self._rng = rng or random.Random()  # noqa: S311 (jitter, not cryptography)

    def backoff(self, attempt: int) -> float:
        """Seconds before reconnect attempt `attempt` (0-based): 1, 2, 4 ... capped at 60,
        scaled by a random 50-100 % so many clients do not reconnect in step."""
        delay = min(BACKOFF_CAP_SECONDS, BACKOFF_BASE_SECONDS * 2 ** min(attempt, 16))
        return delay * (0.5 + self._rng.random() / 2)

    def events(self) -> Generator[Event]:
        socket: Socket | None = None
        attempt = 0
        down_since: float | None = None  # None while data flows
        # Announced on change only. CONNECTED comes with the first update, not the handshake.
        state: StreamState | None = None
        last_frame = 0.0
        try:
            while True:
                lost: str | None = None
                raw = ""
                if socket is None:
                    try:
                        socket = self._connect(self.url)
                        last_frame = self._clock()
                        continue
                    except Exception as exc:  # network boundary: every failure means "retry"
                        lost = repr(exc)
                else:
                    try:
                        raw = socket.recv(self._poll_seconds)
                    except TimeoutError:
                        if self._clock() - last_frame < self._stale_seconds:
                            yield Idle()
                            continue
                        lost = f"no data for {self._stale_seconds:.0f} s"
                    except Exception as exc:  # closed by the peer, reset, protocol error ...
                        lost = repr(exc)
                if lost is None:
                    last_frame = self._clock()
                    try:
                        update = parse_kline(raw)
                    except ValueError as exc:
                        log.warning("stream_frame_skipped", error=str(exc))
                        continue
                    if update is None or update.asset not in self._assets:
                        continue
                    bars, lost = self._in_order(update)
                    if lost is None and state is not StreamState.CONNECTED:
                        # The link works: the next outage starts at 1 s again.
                        state, attempt, down_since = StreamState.CONNECTED, 0, None
                        yield StatusChange(state)
                    yield from bars
                    if lost is None:
                        continue
                log.warning("stream_lost", reason=lost)
                if socket is not None:
                    socket.close()
                    socket = None
                now = self._clock()
                down_since = now if down_since is None else down_since
                away = now - down_since
                was, state = (
                    state,
                    StreamState.RECONNECTING
                    if away < self._degraded_seconds
                    else StreamState.DEGRADED,
                )
                yield StatusChange(state, lost) if state is not was else Idle()
                self._sleep(self.backoff(attempt))
                attempt += 1
        finally:
            if socket is not None:
                socket.close()

    def _in_order(self, update: Kline) -> tuple[list[Kline], str | None]:
        """`update` preceded by the closed bars missing before it, and why the hole could not
        be closed (then `update` itself is held back). Stale updates give nothing."""
        last = self._last_closed[update.asset]
        if update.open_ms <= last:
            return [], None  # a bar that already closed (replayed after a reconnect)
        bars: list[Kline] = []
        if update.open_ms > last + self._interval_ms:
            try:
                missing = self._history(update.asset, last + self._interval_ms, update.open_ms)
            except Exception as exc:  # REST boundary: retried with the next connection
                return [], f"gap fill failed: {exc!r}"
            for bar in missing:
                if not bar.closed or bar.open_ms != last + self._interval_ms:
                    break
                last = self._last_closed[update.asset] = bar.open_ms
                bars.append(bar)
            if update.open_ms != last + self._interval_ms:
                return bars, f"{update.asset}: bars after {last} are still missing"
        if update.closed:
            self._last_closed[update.asset] = update.open_ms
        return [*bars, update], None


class _WebsocketsSocket:
    def __init__(self, url: str) -> None:
        from websockets.sync.client import connect

        self._conn = connect(url, open_timeout=10)

    def recv(self, timeout: float) -> str:
        return str(self._conn.recv(timeout))

    def close(self) -> None:
        self._conn.close()


def websocket_connector(url: str) -> Socket:
    """The real connection (`websockets`, which also answers Binance's pings)."""
    return _WebsocketsSocket(url)
