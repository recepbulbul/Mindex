"""FastAPI application factories. Run locally: `uv run mindex serve`.

`create_app()` is the API alone (tests, OpenAPI); `create_server_app()` also starts the
in-process experiment runner and resumes runs a previous process left unfinished (NF2).
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Response, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from mindex import __version__
from mindex.api import errors
from mindex.api.ratelimit import RateLimiter
from mindex.api.routers import agents, auth, experiments, live, results, studies
from mindex.api.schemas import ApiErrorBody, ExperimentUpdate, Health
from mindex.config import get_settings
from mindex.db.session import get_session, get_sessionmaker
from mindex.memory.embedder import LlamaServerEmbedder
from mindex.services.live import LiveHub, LiveRunner, LiveSupervisor, binance_streams
from mindex.services.runner import ExperimentRunner, InProcessQueue, resume_interrupted
from mindex.telemetry import configure_tracing

API_PREFIX = "/api"
SEARCH_EMBED_TIMEOUT_SECONDS = 5.0

health_router = APIRouter(tags=["system"])


@health_router.get("/health", responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": Health}})
def health(session: Annotated[Session, Depends(get_session)], response: Response) -> Health:
    """Liveness plus database reachability; 503 when degraded so monitors alert on it."""
    try:
        session.execute(text("SELECT 1"))
        db_ok = True
    except SQLAlchemyError:
        db_ok = False
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Health(status="ok" if db_ok else "degraded", database=db_ok)


# Every error is the `{detail, fields?}` envelope (`errors.install`); say so in the schema, so
# the generated frontend types cover it. 422 replaces FastAPI's own validation-error model.
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: {"model": ApiErrorBody, "description": text}
    for code, text in {
        401: "Oturum gerekli",
        403: "Yetki yok",
        404: "Bulunamadı",
        409: "Durumla çakışıyor",
        422: "Geçersiz veri",
    }.items()
}
# Models the routes do not reference directly but the schema documents (PATCH's body).
SCHEMA_ONLY_MODELS = (ExperimentUpdate,)


def _with_schema_only_models(app: FastAPI) -> None:
    build = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = build()
        components = schema.setdefault("components", {}).setdefault("schemas", {})
        for model in SCHEMA_ONLY_MODELS:
            js = model.model_json_schema(by_alias=True, ref_template="#/components/schemas/{model}")
            for name, sub in js.pop("$defs", {}).items():
                components.setdefault(name, sub)
            components.setdefault(model.__name__, js)
        return schema

    app.openapi = openapi


# The API answers JSON only (NF3): never sniffed as another type, never framed, no referrer.
# HSTS belongs to the TLS terminator (Caddy). No CORS middleware on purpose: the UI and the
# API share one origin (Vite proxy in development, Caddy in deployment), so browsers refuse
# every cross-origin read.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
AUTH_PREFIX = f"{API_PREFIX}/auth/"  # responses carry a token or account data: never cached


class SecurityHeaders:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers[name] = value
                if scope["path"].startswith(AUTH_PREFIX):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, send_with_headers)


def create_app(**kwargs: object) -> FastAPI:
    app = FastAPI(
        **kwargs,  # pyright: ignore[reportArgumentType]
        title="Mindex API",
        version=__version__,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
    )
    errors.install(app)
    app.add_middleware(SecurityHeaders)
    app.state.rate_limiter = RateLimiter()
    app.include_router(health_router, prefix=API_PREFIX)
    for router in (
        auth.router,
        agents.router,
        experiments.router,
        results.router,
        studies.router,
    ):
        app.include_router(router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(live.router, prefix=API_PREFIX)
    app.state.live_hub = LiveHub()  # what the live runner publishes, the WebSocket forwards
    _with_schema_only_models(app)
    return app


@asynccontextmanager
async def _runner(app: FastAPI) -> AsyncGenerator[None]:
    configure_tracing(get_settings())  # no-op without the Langfuse keys (NF4)
    sessions = get_sessionmaker()
    settings = get_settings()
    runner = ExperimentRunner(sessions, settings)
    live_runner = LiveRunner(runner, app.state.live_hub, binance_streams(settings))
    work = LiveSupervisor(runner, live_runner)  # live experiments get their own thread
    jobs = InProcessQueue(work)
    app.state.job_queue = jobs
    # The memory screen's search embeds the query; a person waits for it, so a short timeout
    # (the runner's own embedder keeps the LLM timeout). Unreachable -> substring search.
    app.state.embedder = LlamaServerEmbedder(
        settings.embedding_base_url, settings.embedding_model, timeout=SEARCH_EMBED_TIMEOUT_SECONDS
    )
    resume_interrupted(sessions, jobs)
    try:
        yield
    finally:
        # The current day is committed or rolled back as a whole; restart resumes it.
        jobs.close(timeout=5)
        work.close(timeout=5)


def create_server_app() -> FastAPI:
    return create_app(lifespan=_runner)
