"""Binance kline stream (F4): parsing, reconnection with backoff, gap filling, stale data.

No network: the socket, the REST history, the clock and `sleep` are fakes.
"""

import json
import random
from collections.abc import Iterator, Sequence
from itertools import islice

import pytest

from mindex.data.sources import DAY_MS
from mindex.data.stream import (
    Event,
    Idle,
    Kline,
    KlineStream,
    StatusChange,
    StreamState,
    parse_kline,
    stream_url,
)
from mindex.domain.decision import Asset

D0 = 1_790_000_000_000 // DAY_MS * DAY_MS  # some UTC midnight
BTC, ETH = Asset.BTC, Asset.ETH


def frame(asset: Asset, day: int, close: float, *, closed: bool = False) -> str:
    """A combined-stream kline frame as Binance sends it (numbers as strings)."""
    k = {
        "t": D0 + day * DAY_MS,
        "T": D0 + (day + 1) * DAY_MS - 1,
        "s": f"{asset}USDT",
        "i": "1d",
        "o": "100.0",
        "c": str(close),
        "h": str(max(100.0, close) + 1),
        "l": "99.0",
        "v": "12.5",
        "x": closed,
    }
    data = {"e": "kline", "E": D0, "s": f"{asset}USDT", "k": k}
    return json.dumps({"stream": f"{asset.lower()}usdt@kline_1d", "data": data})


def bar(asset: Asset, day: int, close: float = 100.0, *, closed: bool = True) -> Kline:
    return Kline(asset, D0 + day * DAY_MS, 100.0, max(100.0, close) + 1, 99.0, close, 12.5, closed)


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class FakeSocket:
    """Plays a script: a string is a frame, an exception is raised; then it times out."""

    def __init__(self, script: Sequence[str | BaseException], clock: Clock) -> None:
        self.script = list(script)
        self.clock = clock
        self.closed = False

    def recv(self, timeout: float) -> str:
        if not self.script:
            self.clock.now += timeout
            raise TimeoutError
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    def close(self) -> None:
        self.closed = True


class FakeNet:
    """`connect` hands out the scripted sockets; an exception in the script is a refusal."""

    def __init__(self, clock: Clock, *connections: Sequence[str | BaseException] | Exception):
        self.clock = clock
        self.connections = list(connections)
        self.urls: list[str] = []
        self.sockets: list[FakeSocket] = []
        self.history_calls: list[tuple[Asset, int, int]] = []
        self.history_bars: list[Kline] = []
        self.history_error: Exception | None = None

    def connect(self, url: str) -> FakeSocket:
        self.urls.append(url)
        script = self.connections.pop(0) if self.connections else OSError("network down")
        if isinstance(script, Exception):
            raise script
        self.sockets.append(FakeSocket(script, self.clock))
        return self.sockets[-1]

    def history(self, asset: Asset, since_ms: int, until_ms: int) -> list[Kline]:
        self.history_calls.append((asset, (since_ms - D0) // DAY_MS, (until_ms - D0) // DAY_MS))
        if self.history_error is not None:
            raise self.history_error
        return [
            b for b in self.history_bars if b.asset == asset and since_ms <= b.open_ms < until_ms
        ]


def make(net: FakeNet, *assets: Asset, last_day: int = 0) -> KlineStream:
    return KlineStream(
        net.connect,
        net.history,
        assets or (BTC,),
        {a: D0 + last_day * DAY_MS for a in assets or (BTC,)},
        sleep=net.clock.sleep,
        clock=net.clock,
        rng=random.Random(7),  # noqa: S311 (jitter)
    )


def klines(events: Iterator[Event], n: int) -> list[Kline]:
    return list(islice((e for e in events if isinstance(e, Kline)), n))


def states(events: Sequence[Event]) -> list[StreamState]:
    return [e.state for e in events if isinstance(e, StatusChange)]


# ---------------------------------------------------------------- parsing


def test_parses_a_binance_kline_frame() -> None:
    assert parse_kline(frame(BTC, 1, 101.5, closed=True)) == bar(BTC, 1, 101.5)
    assert parse_kline(frame(ETH, 1, 98.0)) == bar(ETH, 1, 98.0, closed=False)


@pytest.mark.parametrize(
    "raw",
    [
        '{"result": null, "id": 1}',  # subscription ack
        '{"e": "trade", "s": "BTCUSDT"}',  # another event type
        frame(BTC, 1, 101.0).replace('"1d"', '"1m"'),  # another interval
        frame(BTC, 1, 101.0).replace("BTCUSDT", "BTCEUR"),  # another quote currency
    ],
)
def test_other_frames_are_not_klines(raw: str) -> None:
    assert parse_kline(raw) is None


@pytest.mark.parametrize("raw", ["not json", "[1, 2]", '{"e": "kline"}', '{"e":"kline","k":{}}'])
def test_malformed_frames_raise(raw: str) -> None:
    with pytest.raises(ValueError, match=r".+"):
        parse_kline(raw)


def test_url_subscribes_every_asset() -> None:
    assert stream_url([BTC, ETH]) == (
        "wss://stream.binance.com:9443/stream?streams=btcusdt@kline_1d/ethusdt@kline_1d"
    )


# ---------------------------------------------------------------- normal flow


def test_yields_updates_and_announces_the_connection_with_the_first_one() -> None:
    clock = Clock()
    net = FakeNet(clock, [frame(BTC, 1, 101.0), "not json", frame(BTC, 1, 102.0, closed=True)])
    events = list(islice(make(net).events(), 3))
    assert events == [
        StatusChange(StreamState.CONNECTED),
        bar(BTC, 1, 101.0, closed=False),
        bar(BTC, 1, 102.0),  # the malformed frame in between is skipped, not fatal
    ]
    assert net.history_calls == []


def test_quiet_moments_yield_idle_so_the_consumer_can_stop() -> None:
    clock = Clock()
    net = FakeNet(clock, [frame(BTC, 1, 101.0)])
    events = list(islice(make(net).events(), 4))
    assert events[2:] == [Idle(), Idle()]


def test_closing_the_generator_closes_the_socket() -> None:
    clock = Clock()
    net = FakeNet(clock, [frame(BTC, 1, 101.0)])
    events = make(net).events()
    next(events)
    events.close()
    assert net.sockets[0].closed


def test_unsubscribed_assets_are_ignored() -> None:
    clock = Clock()
    net = FakeNet(clock, [frame(ETH, 1, 50.0), frame(BTC, 1, 101.0)])
    assert klines(make(net).events(), 1) == [bar(BTC, 1, 101.0, closed=False)]


# ---------------------------------------------------------------- reconnection


def test_reconnects_and_resubscribes_after_the_connection_drops() -> None:
    clock = Clock()
    net = FakeNet(
        clock,
        [frame(BTC, 1, 101.0), ConnectionResetError("reset by peer")],
        [frame(BTC, 1, 103.0)],
    )
    stream = make(net, BTC, ETH)
    events = list(islice(stream.events(), 5))
    assert [type(e) for e in events] == [StatusChange, Kline, StatusChange, StatusChange, Kline]
    assert states(events) == [
        StreamState.CONNECTED,
        StreamState.RECONNECTING,
        StreamState.CONNECTED,
    ]
    assert net.sockets[0].closed
    # The subscription travels in the URL: the second connection asks for the same streams.
    assert net.urls == [stream.url, stream.url]
    assert "btcusdt@kline_1d/ethusdt@kline_1d" in stream.url
    assert len(clock.sleeps) == 1  # waited once before reconnecting


def test_backoff_doubles_to_a_cap_with_jitter() -> None:
    clock = Clock()
    refusals = [OSError("refused")] * 9
    net = FakeNet(clock, *refusals, [frame(BTC, 1, 101.0)])
    events = make(net).events()
    assert klines(events, 1) == [bar(BTC, 1, 101.0, closed=False)]
    caps = [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0, 60.0, 60.0]
    assert len(clock.sleeps) == len(caps)
    for slept, cap in zip(clock.sleeps, caps, strict=True):
        assert cap / 2 <= slept <= cap  # 50-100 % of 1, 2, 4 ... 60 s
    assert len({round(s / c, 6) for s, c in zip(clock.sleeps, caps, strict=True)}) > 1  # jitter


def test_backoff_starts_over_once_data_flows_again() -> None:
    clock = Clock()
    net = FakeNet(
        clock,
        OSError("refused"),
        OSError("refused"),
        OSError("refused"),
        [frame(BTC, 1, 101.0), OSError("dropped")],
        [frame(BTC, 1, 102.0)],
    )
    assert len(klines(make(net).events(), 2)) == 2
    assert clock.sleeps[3] <= 1.0  # not 8 s: the fourth wait is a first attempt again


def test_degraded_after_five_minutes_without_a_connection_and_keeps_retrying() -> None:
    clock = Clock()
    net = FakeNet(clock, *[OSError("refused")] * 16, [frame(BTC, 1, 101.0)])
    seen: list[Event] = []
    degraded_at: float | None = None
    for event in make(net).events():
        seen.append(event)
        if isinstance(event, StatusChange) and event.state is StreamState.DEGRADED:
            degraded_at = clock.now
        if isinstance(event, Kline):
            break
    assert states(seen) == [
        StreamState.RECONNECTING,
        StreamState.DEGRADED,  # once, however long the outage lasts
        StreamState.CONNECTED,
    ]
    assert degraded_at is not None
    assert 300.0 <= degraded_at < 360.0 + 60.0  # at the first attempt after five minutes
    assert seen[-1] == bar(BTC, 1, 101.0, closed=False)  # it recovered by itself


def test_a_connection_that_accepts_but_stays_silent_does_not_reset_the_outage() -> None:
    clock = Clock()
    silent: list[str | BaseException] = []
    net = FakeNet(clock, *[silent] * 12)  # twelve handshakes, never a frame
    seen = list(islice(make(net).events(), 500))
    assert StreamState.CONNECTED not in states(seen)
    assert states(seen).count(StreamState.DEGRADED) == 1


# ---------------------------------------------------------------- stale data


def test_silence_is_treated_as_a_dead_connection() -> None:
    clock = Clock()
    net = FakeNet(clock, [frame(BTC, 1, 101.0)], [frame(BTC, 1, 105.0)])
    seen: list[Event] = []
    for event in make(net).events():
        seen.append(event)
        if event == bar(BTC, 1, 105.0, closed=False):
            break
    lost = next(e for e in seen if isinstance(e, StatusChange) and e.reason)
    assert lost == StatusChange(StreamState.RECONNECTING, "no data for 30 s")
    assert sum(isinstance(e, Idle) for e in seen) >= 29  # polled every second until then
    assert net.sockets[0].closed
    assert len(net.sockets) == 2


def test_updates_of_an_already_closed_bar_are_dropped() -> None:
    clock = Clock()
    net = FakeNet(
        clock,
        [
            frame(BTC, 1, 101.0, closed=True),
            frame(BTC, 1, 999.0),  # late update of the bar that just closed
            frame(BTC, 1, 999.0, closed=True),  # and a duplicate close
            frame(BTC, 2, 102.0),
        ],
    )
    assert klines(make(net).events(), 2) == [bar(BTC, 1, 101.0), bar(BTC, 2, 102.0, closed=False)]


# ---------------------------------------------------------------- gaps


def test_bars_closed_during_an_outage_are_fetched_and_delivered_in_order() -> None:
    clock = Clock()
    net = FakeNet(
        clock,
        [frame(BTC, 1, 101.0, closed=True), OSError("dropped")],
        [frame(BTC, 4, 104.0)],  # days 2 and 3 closed while the stream was away
    )
    net.history_bars = [bar(BTC, 2, 102.0), bar(BTC, 3, 103.0)]
    got = klines(make(net).events(), 4)
    assert got == [
        bar(BTC, 1, 101.0),
        bar(BTC, 2, 102.0),
        bar(BTC, 3, 103.0),
        bar(BTC, 4, 104.0, closed=False),
    ]
    assert net.history_calls == [(BTC, 2, 4)]  # exactly the hole, not the open bar


def test_the_first_connection_fills_everything_since_the_last_known_bar() -> None:
    clock = Clock()
    net = FakeNet(clock, [frame(BTC, 3, 103.0)])
    net.history_bars = [bar(BTC, 1, 101.0), bar(BTC, 2, 102.0)]
    got = klines(make(net).events(), 3)
    assert [k.open_ms for k in got] == [D0 + d * DAY_MS for d in (1, 2, 3)]
    assert [k.closed for k in got] == [True, True, False]


def test_a_failed_gap_fill_holds_newer_bars_back_and_retries() -> None:
    clock = Clock()
    net = FakeNet(clock, [frame(BTC, 3, 103.0)], [frame(BTC, 3, 103.5)])
    net.history_error = OSError("REST down")
    events = make(net).events()
    first = list(islice(events, 1))
    assert first == [
        StatusChange(StreamState.RECONNECTING, "gap fill failed: OSError('REST down')")
    ]
    assert net.sockets[0].closed
    net.history_error = None
    net.history_bars = [bar(BTC, 1, 101.0), bar(BTC, 2, 102.0)]
    got = klines(events, 3)
    assert [k.close for k in got] == [101.0, 102.0, 103.5]
    assert net.history_calls == [(BTC, 1, 3), (BTC, 1, 3)]


def test_a_partial_gap_fill_delivers_what_is_contiguous_and_retries_the_rest() -> None:
    clock = Clock()
    net = FakeNet(clock, [frame(BTC, 4, 104.0)], [frame(BTC, 4, 104.5)])
    net.history_bars = [bar(BTC, 1, 101.0), bar(BTC, 3, 103.0)]  # day 2 is missing
    events = make(net).events()
    first = list(islice(events, 2))
    assert first[0] == bar(BTC, 1, 101.0)
    assert isinstance(first[1], StatusChange)
    assert first[1].state is StreamState.RECONNECTING
    net.history_bars.append(bar(BTC, 2, 102.0))
    net.history_bars.sort(key=lambda b: b.open_ms)
    assert [k.close for k in klines(events, 3)] == [102.0, 103.0, 104.5]
    assert net.history_calls == [(BTC, 1, 4), (BTC, 2, 4)]


def test_a_history_answer_with_an_open_bar_is_not_taken_as_closed() -> None:
    clock = Clock()
    net = FakeNet(clock, [frame(BTC, 2, 102.0)])
    net.history_bars = [bar(BTC, 1, 101.0, closed=False)]
    first = next(make(net).events())
    assert isinstance(first, StatusChange)
    assert first.state is StreamState.RECONNECTING
