"""`/ws/experiments/{id}`: the live screen's push channel (F4, F5; docs/03-flows.md, flow 3).

The browser cannot send an `Authorization` header on a WebSocket, and a token in the URL
would end up in access logs, so the first frame authenticates:

    -> {"token": "<JWT>", "after": 41}      `after`: the last `seq` seen, on a reconnect
    <- {"type": "status", "seq": 42, "stream": "connected", "llmDown": false}
    <- {"type": "tick", "seq": 43, "at": "...", "candles": {...}, "leaderboard": [...]}
    <- {"type": "day", "seq": 44, "day": "2026-11-28"}     a day was settled: refetch

`candles` are the bars still open (one per asset, BTC always among them); `leaderboard` values
each portfolio at their prices. Without `after` the newest status and tick are sent first (the
current picture); with it, everything missed since. Any signed-in user may listen, as with the
read endpoints. Close codes: 4401 no valid session, 4404 no such experiment.
"""

import asyncio
import uuid
from collections.abc import Iterator
from typing import Any, cast

from fastapi import APIRouter, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from mindex.api.security import InvalidTokenError, decode_token
from mindex.config import Settings, get_settings
from mindex.db.models import Experiment, User
from mindex.db.session import get_session
from mindex.services.live import LiveHub, Message

router = APIRouter(tags=["live"])

UNAUTHENTICATED = 4401
NOT_FOUND = 4404
HELLO_TIMEOUT_SECONDS = 10.0
QUEUE_SIZE = 256  # per browser; a client this far behind loses messages, not the server memory


def _authorise(app: FastAPI, token: object, experiment_id: str) -> uuid.UUID | int:
    """The experiment's id, or the close code. Runs in the threadpool with a session of its
    own, so a listening browser does not hold a database connection."""
    overrides = app.dependency_overrides
    settings = cast(Settings, overrides.get(get_settings, get_settings)())
    sessions = cast(Iterator[Session], overrides.get(get_session, get_session)())
    try:
        session = next(sessions)
        try:
            claims = decode_token(settings, token if isinstance(token, str) else "")
            key = uuid.UUID(experiment_id)
        except InvalidTokenError:
            return UNAUTHENTICATED
        except ValueError:
            return NOT_FOUND
        if session.get(User, claims.user_id) is None:
            return UNAUTHENTICATED
        return key if session.get(Experiment, key) is not None else NOT_FOUND
    finally:
        cast(Any, sessions).close()


@router.websocket("/ws/experiments/{experiment_id}")
async def live_feed(ws: WebSocket, experiment_id: str) -> None:
    await ws.accept()
    try:
        hello = await asyncio.wait_for(ws.receive_json(), HELLO_TIMEOUT_SECONDS)
    except (TimeoutError, ValueError, KeyError):
        await ws.close(UNAUTHENTICATED)
        return
    except WebSocketDisconnect:
        return
    first = cast(dict[str, Any], hello) if isinstance(hello, dict) else {}
    key = await run_in_threadpool(_authorise, ws.app, first.get("token"), experiment_id)
    if isinstance(key, int):
        await ws.close(key)
        return
    after = first.get("after")
    hub = cast(LiveHub, ws.app.state.live_hub)
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[Message] = asyncio.Queue(QUEUE_SIZE)

    def enqueue(message: Message) -> None:
        if not queue.full():
            queue.put_nowait(message)

    backlog, unsubscribe = hub.subscribe(
        key,
        after if isinstance(after, int) and not isinstance(after, bool) else None,
        lambda message: cast(None, loop.call_soon_threadsafe(enqueue, message)),
    )

    async def forward() -> None:
        for message in backlog:
            await ws.send_json(message)
        while True:
            await ws.send_json(await queue.get())

    sender = asyncio.create_task(forward())
    try:
        while True:
            await ws.receive_text()  # nothing is expected; this notices the disconnect
    except WebSocketDisconnect:
        pass
    finally:
        sender.cancel()
        unsubscribe()
