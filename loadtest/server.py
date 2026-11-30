"""Load-test server for NF1 (#16): the real API and live runner behind a fake Binance.

Everything from the stream parser to the browser WebSocket is production code
(`KlineStream` -> `LiveRunner` -> `LiveHub` -> `/api/ws/experiments/{id}`); only the socket
and the REST history are replaced, as in `backend/tests/test_live.py`. The fake socket sends
open-bar updates in real time and writes the moment it sent each one into the bar's `volume`
(epoch milliseconds), which the tick carries to the viewer unchanged: that is how the clients
measure feed -> viewer latency without any change to the server.

Run from `backend/` (see README.md). Refuses any database whose name does not end in `_load`.
"""

import argparse
import json
import math
import os
import time
from collections.abc import AsyncGenerator, Mapping, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Any

import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import make_url, select

from mindex.api.app import create_app
from mindex.api.deps import get_job_queue
from mindex.api.security import hash_password, issue_token
from mindex.config import get_settings
from mindex.data.sources import DAY_MS, from_ms, to_ms
from mindex.data.stream import Kline, KlineStream
from mindex.db.models import User, UserRole
from mindex.db.session import get_sessionmaker
from mindex.domain.decision import Asset
from mindex.services.live import LiveRunner, LiveSupervisor
from mindex.services.runner import (
    LIVE_FIRST_DAY,
    ExperimentRunner,
    InProcessQueue,
    resume_interrupted,
)

VIEWER = "yuk-izleyici@mindex.dev"
RESEARCHER = "yuk-arastirmaci@mindex.dev"
PASSWORD_ENV = "LOADTEST_PASSWORD"  # noqa: S105 (the variable's name, not a password)
AGENTS = ["equal-weight", "ma-cross", "buy-hold-btc"]  # rule-based only: no LLM, no PPO
ASSETS = [Asset.BTC, Asset.ETH]


def close_of(asset: Asset, day: date) -> float:
    """The deterministic price path of the live tests: BTC trends up, ETH oscillates."""
    i = (day - LIVE_FIRST_DAY).days
    return round(100.0 * 1.01**i if asset is Asset.BTC else 50.0 + 10.0 * math.sin(i / 3), 6)


def closed_bar(asset: Asset, day: date) -> Kline:
    c = close_of(asset, day)
    o = round(c * 0.995, 6)
    return Kline(asset, to_ms(day), o, max(o, c) * 1.01, min(o, c) * 0.99, c, 1000.0, True)


def history(asset: Asset, since_ms: int, until_ms: int) -> list[Kline]:
    return [closed_bar(asset, from_ms(ms)) for ms in range(since_ms, until_ms, DAY_MS)]


class RealTimeFeed:
    """A socket that sends `rate` open-bar frames a second, one asset after the other."""

    def __init__(self, rate: float) -> None:
        self.interval = 1.0 / rate
        self.next_at = time.monotonic()
        self.sent = 0

    def recv(self, timeout: float) -> str:
        wait = self.next_at - time.monotonic()
        if wait > timeout:
            time.sleep(timeout)
            raise TimeoutError
        if wait > 0:
            time.sleep(wait)
        self.next_at = max(self.next_at + self.interval, time.monotonic())
        self.sent += 1
        asset = ASSETS[self.sent % len(ASSETS)]
        day = datetime.now(UTC).date()
        base = close_of(asset, day)
        price = base * (1 + 0.01 * math.sin(self.sent / 50))
        k = {
            "t": to_ms(day),
            "s": f"{asset}USDT",
            "i": "1d",
            "o": repr(base * 0.995),
            "h": repr(base * 1.02),
            "l": repr(base * 0.98),
            "c": repr(price),
            "v": repr(time.time() * 1000),  # when this frame left the "exchange"
            "x": False,
        }
        return json.dumps({"stream": "x", "data": {"e": "kline", "k": k}})

    def close(self) -> None:
        pass


def seed(password: str) -> None:
    """The two users and, unless one is already active, a started live experiment. It is left
    `queued`; the server picks it up on startup like any interrupted run."""
    settings = get_settings()
    with get_sessionmaker()() as session:
        for email, role in ((VIEWER, UserRole.VIEWER), (RESEARCHER, UserRole.RESEARCHER)):
            user = session.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(email=email, password_hash="", role=role)
                session.add(user)
            user.password_hash = hash_password(password)
        session.commit()
        researcher = session.scalar(select(User).where(User.email == RESEARCHER))
        assert researcher is not None  # noqa: S101
        token = issue_token(settings, researcher.id, researcher.role)
    app = create_app()
    queued: list[object] = []
    app.dependency_overrides[get_job_queue] = lambda: type("Q", (), {"submit": queued.append})()
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        active = [
            e
            for e in client.get("/api/experiments", headers=headers).json()
            if e["mode"] == "live" and e["status"] in ("queued", "running")
        ]
        if active:
            return
        body: dict[str, Any] = {
            "name": "NF1 yük testi",
            "mode": "live",
            "condition": "C0",
            "startDate": (datetime.now(UTC).date() - timedelta(days=5)).isoformat(),
            "endDate": None,
            "assets": [str(a) for a in ASSETS],
            "agentIds": AGENTS,
            "seed": 7,
            "commissionRate": 0.001,
            "slippageBps": 5,
        }
        created = client.post("/api/experiments", json=body, headers=headers)
        created.raise_for_status()
        started = client.post(f"/api/experiments/{created.json()['id']}/start", headers=headers)
        started.raise_for_status()


def server_app(rate: float) -> FastAPI:
    """`create_server_app()` with the fake feed in place of `binance_streams`."""

    def streams(assets: Sequence[Asset], last_closed: Mapping[Asset, int]) -> KlineStream:
        return KlineStream(lambda url: RealTimeFeed(rate), history, assets, last_closed)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        sessions = get_sessionmaker()
        runner = ExperimentRunner(sessions, get_settings())
        work = LiveSupervisor(runner, LiveRunner(runner, app.state.live_hub, streams))
        jobs = InProcessQueue(work)
        app.state.job_queue = jobs
        resume_interrupted(sessions, jobs)
        try:
            yield
        finally:
            jobs.close(timeout=5)
            work.close(timeout=5)

    return create_app(lifespan=lifespan)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--rate", type=float, default=20.0, help="feed frames per second")
    args = parser.parse_args()
    database = make_url(get_settings().database_url).database or ""
    if not database.endswith("_load"):
        raise SystemExit(f"MINDEX_DATABASE_URL '_load' ile biten bir veritabanı olmalı: {database}")
    password = os.environ.get(PASSWORD_ENV)
    if not password:
        raise SystemExit(f"{PASSWORD_ENV} ortam değişkeni gerekli (yük testi kullanıcılarına)")
    seed(password)
    uvicorn.run(server_app(args.rate), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
