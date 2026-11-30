"""NF1 (#16) measurement without k6: N viewers on the live WebSocket, tick -> receipt latency.

The same measurement as `nf1_viewers.k6.js`, with the backend's own dependencies only
(`websockets`, standard library). Two latencies per received tick:

- publish -> viewer: receipt time minus the tick's `at` (stamped by the server on publish);
- feed -> viewer: receipt time minus the emission time `loadtest/server.py` writes into the
  open bar's `volume` (only meaningful against that server).

Both clocks are this machine's wall clock, so the numbers are only valid on one host.
Exit code 1 when NF1 fails (p95 >= 500 ms or errors >= 1 %).
"""

import argparse
import asyncio
import json
import os
import statistics
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

P95_LIMIT_MS = 500.0
ERROR_LIMIT = 0.01
VIEWER = "yuk-izleyici@mindex.dev"


def call(url: str, body: dict[str, str] | None = None, token: str | None = None) -> Any:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers=headers)  # noqa: S310 (http, local)
    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
        return json.load(response)


@dataclass
class Result:
    publish_ms: list[float] = field(default_factory=list[float])
    feed_ms: list[float] = field(default_factory=list[float])
    connected: int = 0
    failed: int = 0  # connections refused or lost before the end
    missed: int = 0  # sequence numbers a viewer never received
    seqs: set[int] = field(default_factory=set[int])


async def viewer(url: str, token: str, start_at: float, end_at: float, result: Result) -> None:
    last_seq: int | None = None
    try:
        async with connect(url, open_timeout=10) as ws:
            await ws.send(json.dumps({"token": token}))
            result.connected += 1
            while True:
                left = end_at - time.time()
                if left <= 0:
                    return
                try:
                    raw = await asyncio.wait_for(ws.recv(), left)
                except TimeoutError:
                    return
                now = time.time()
                message = json.loads(raw)
                if now < start_at:  # warm-up: the backlog's old tick, viewers still connecting
                    last_seq = message["seq"]
                    continue
                if last_seq is not None:
                    result.missed += message["seq"] - last_seq - 1
                last_seq = message["seq"]
                if message["type"] != "tick":
                    continue
                result.seqs.add(message["seq"])
                at = datetime.fromisoformat(message["at"]).timestamp()
                result.publish_ms.append((now - at) * 1000)
                sent = max(c["volume"] for c in message["candles"].values())
                result.feed_ms.append(now * 1000 - sent)
    except (OSError, WebSocketException, TimeoutError):
        result.failed += 1


def line(name: str, values: list[float]) -> str:
    if len(values) < 2:
        return f"{name}: ölçüm yok"
    q = statistics.quantiles(values, n=100, method="inclusive")
    return (
        f"{name}: n={len(values)} p50={q[49]:.1f} ms p95={q[94]:.1f} ms "
        f"p99={q[98]:.1f} ms max={max(values):.1f} ms"
    )


async def run(args: argparse.Namespace, ws_url: str, token: str) -> Result:
    result = Result()
    start_at = time.time() + args.warmup
    end_at = start_at + args.duration
    await asyncio.gather(
        *(viewer(ws_url, token, start_at, end_at, result) for _ in range(args.viewers))
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    parser.add_argument("--viewers", type=int, default=50)
    parser.add_argument("--duration", type=float, default=60.0, help="measured seconds")
    parser.add_argument("--warmup", type=float, default=5.0, help="seconds before measuring")
    parser.add_argument("--experiment", default=None, help="default: the running live one")
    args = parser.parse_args()

    api = f"{args.url}/api"
    password = os.environ["LOADTEST_PASSWORD"]
    token = call(f"{api}/auth/login", {"email": VIEWER, "password": password})["token"]
    experiment = args.experiment or next(
        e["id"]
        for e in call(f"{api}/experiments", token=token)
        if e["mode"] == "live" and e["status"] == "running"
    )
    ws_url = f"{api.replace('http', 'ws', 1)}/ws/experiments/{experiment}"
    result = asyncio.run(run(args, ws_url, token))

    ticks = len(result.publish_ms)
    errors = result.failed + result.missed
    rate = errors / max(1, ticks + errors)
    print(f"izleyici: {args.viewers} (bağlanan {result.connected}, kopan {result.failed})")
    print(f"süre: {args.duration:.0f} sn, yayınlanan tick: {len(result.seqs)}, alınan: {ticks}")
    print(line("yayın -> izleyici", result.publish_ms))
    print(line("akış  -> izleyici", result.feed_ms))
    print(f"kaçan mesaj: {result.missed}, hata oranı: %{rate * 100:.2f}")
    worst = max(
        statistics.quantiles(v, n=100, method="inclusive")[94] if len(v) > 1 else float("inf")
        for v in (result.publish_ms, result.feed_ms)
    )
    passed = worst < P95_LIMIT_MS and rate < ERROR_LIMIT and result.connected == args.viewers
    print(f"NF1 (p95 < {P95_LIMIT_MS:.0f} ms, hata < %1): {'GEÇTİ' if passed else 'KALDI'}")
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
