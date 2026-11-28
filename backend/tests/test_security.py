"""NF3: rate limiting on the authentication endpoints and the API's security headers.

Hashing, tokens and roles are in test_auth.py; MCP limits in test_mcp.py; the forum's
prompt-injection set in test_forum_adversarial.py.
"""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from mindex.api import security
from mindex.api.app import create_app
from mindex.api.deps import TOO_MANY_REQUESTS
from mindex.api.ratelimit import RateLimiter
from mindex.config import Settings, get_settings
from mindex.db.models import User, UserRole
from mindex.db.session import get_session

WINDOW = 300
LIMITS = {
    "rate_limit_window_seconds": WINDOW,
    "login_attempts_per_account": 3,
    "login_attempts_per_client": 5,
    "registrations_per_client": 2,
}
SETTINGS = Settings(_env_file=None, jwt_secret=SecretStr("x" * 64), **LIMITS)  # pyright: ignore[reportCallIssue]
PASSWORD = "dogru-parola-123"
WRONG = "yanlis-parola"


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


# ---------------------------------------------------------------- the limiter


def test_limiter_allows_the_limit_then_reports_the_wait() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock)
    assert [limiter.hit("k", 2, 60) for _ in range(2)] == [0.0, 0.0]
    assert limiter.hit("k", 2, 60) == 60.0
    assert limiter.hit("other", 2, 60) == 0.0  # keys are independent
    clock.now += 45
    assert limiter.hit("k", 2, 60) == 15.0  # refused requests do not extend the wait
    clock.now += 15
    assert limiter.hit("k", 2, 60) == 0.0  # the window slid past the first hits


def test_limiter_window_slides_hit_by_hit() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock)
    limiter.hit("k", 2, 60)
    clock.now += 40
    limiter.hit("k", 2, 60)
    clock.now += 20  # the first hit is 60 s old and gone, the second is 20 s old
    assert limiter.hit("k", 2, 60) == 0.0
    assert limiter.hit("k", 2, 60) == 40.0


def test_limiter_reset_zero_limit_and_memory() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock)
    assert all(limiter.hit("off", 0, 60) == 0.0 for _ in range(100))  # 0: no limit
    limiter.hit("k", 1, 60)
    limiter.reset("k")
    assert limiter.hit("k", 1, 60) == 0.0
    for i in range(50):
        limiter.hit(f"key-{i}", 1, 60)
    clock.now += 61
    limiter.hit("fresh", 1, 60)
    assert len(limiter) == 1  # idle keys are forgotten, not kept forever


# ---------------------------------------------------------------- API (needs the database)


class Api:
    def __init__(self, app: FastAPI, http: TestClient, clock: FakeClock) -> None:
        self.app = app
        self.http = http
        self.clock = clock

    def login(self, email: str, password: str = WRONG, client: str = "c1") -> int:
        return self.http.post(
            "/api/auth/login",
            json={"email": email, "password": password},
            headers={"X-Test-Client": client},
        ).status_code


@pytest.fixture
def api(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> Iterator[Api]:
    app = create_app()
    clock = FakeClock()
    app.state.rate_limiter = RateLimiter(clock)

    def session_override() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_settings] = lambda: SETTINGS

    # TestClient always connects from one address; the test header stands in for the peer.
    def test_client(request: Request) -> str:
        return request.headers.get("X-Test-Client", "c1")

    monkeypatch.setattr("mindex.api.routers.auth.client_address", test_client)
    db_session.add(
        User(
            email="kayitli@mindex.dev",
            password_hash=security.hash_password(PASSWORD),
            role=UserRole.VIEWER,
        )
    )
    db_session.commit()
    with TestClient(app) as http:
        yield Api(app, http, clock)


@pytest.mark.db
def test_login_is_limited_per_account_with_retry_after(api: Api) -> None:
    email = "kayitli@mindex.dev"
    # Each attempt from another address: only the account limit can trip.
    assert [api.login(email, client=f"c{i}") for i in range(3)] == [401, 401, 401]
    api.clock.now += 100
    res = api.http.post(
        "/api/auth/login",
        json={"email": email, "password": PASSWORD},  # even the right password must wait
        headers={"X-Test-Client": "c9"},
    )
    assert res.status_code == 429
    assert res.json() == {"detail": TOO_MANY_REQUESTS}
    assert res.headers["Retry-After"] == "200"
    assert res.headers["Cache-Control"] == "no-store"
    api.clock.now += 200
    assert api.login(email, PASSWORD, client="c9") == 200


@pytest.mark.db
def test_unknown_and_known_accounts_are_limited_alike(api: Api) -> None:
    """A 429 must not tell which e-mails are registered (no user enumeration)."""
    for email in ("kayitli@mindex.dev", "yok@mindex.dev"):
        statuses = [api.login(email, client=f"{email}-{i}") for i in range(4)]
        assert statuses == [401, 401, 401, 429], email


@pytest.mark.db
def test_account_limit_ignores_e_mail_case(api: Api) -> None:
    emails = [
        "kayitli@mindex.dev",
        "KAYITLI@mindex.dev",
        "Kayitli@Mindex.Dev",
        "kayitli@mindex.dev",
    ]
    assert [api.login(e, client=f"c{i}") for i, e in enumerate(emails)] == [401, 401, 401, 429]


@pytest.mark.db
def test_successful_login_clears_the_accounts_failures(api: Api) -> None:
    email = "kayitli@mindex.dev"
    assert [api.login(email, client="a"), api.login(email, client="b")] == [401, 401]
    assert api.login(email, PASSWORD, client="c") == 200
    assert [api.login(email, client=f"d{i}") for i in range(3)] == [401, 401, 401]


@pytest.mark.db
def test_login_is_limited_per_client_across_accounts(api: Api) -> None:
    """Password spraying: one address trying many accounts."""
    statuses = [api.login(f"hedef{i}@mindex.dev", client="sprayer") for i in range(6)]
    assert statuses == [401] * 5 + [429]
    assert api.login("hedef9@mindex.dev", client="someone-else") == 401
    # A successful login does not clear the address's count.
    assert api.login("kayitli@mindex.dev", PASSWORD, client="sprayer") == 429


@pytest.mark.db
def test_registration_is_limited_per_client(api: Api) -> None:
    def register(i: int, client: str = "c1") -> int:
        return api.http.post(
            "/api/auth/register",
            json={"email": f"yeni{i}@mindex.dev", "password": PASSWORD},
            headers={"X-Test-Client": client},
        ).status_code

    assert [register(i) for i in range(3)] == [201, 201, 429]
    assert register(3, client="c2") == 201
    api.clock.now += WINDOW
    assert register(4) == 201


@pytest.mark.db
def test_limits_can_be_switched_off(api: Api) -> None:
    off = SETTINGS.model_copy(
        update={"login_attempts_per_account": 0, "login_attempts_per_client": 0}
    )
    api.app.dependency_overrides[get_settings] = lambda: off
    assert {api.login("kayitli@mindex.dev") for _ in range(8)} == {401}


def test_default_limits_are_on() -> None:
    s = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]
    assert 0 < s.login_attempts_per_account < s.login_attempts_per_client
    assert s.registrations_per_client > 0
    assert s.mcp_requests_per_minute > 0


# ---------------------------------------------------------------- headers


def test_every_response_carries_the_security_headers_and_no_cors() -> None:
    http = TestClient(create_app())
    for res in (
        http.get("/api/openapi.json"),
        http.get("/api/auth/me"),  # 401
        http.get("/api/yok"),  # 404
        http.get("/api/openapi.json", headers={"Origin": "https://evil.example"}),
    ):
        assert res.headers["X-Content-Type-Options"] == "nosniff"
        assert res.headers["X-Frame-Options"] == "DENY"
        assert res.headers["Referrer-Policy"] == "no-referrer"
        # Same origin by design: no cross-origin site may read the API.
        assert "Access-Control-Allow-Origin" not in res.headers
    assert http.get("/api/auth/me").headers["Cache-Control"] == "no-store"
    assert "Cache-Control" not in http.get("/api/openapi.json").headers
    preflight = http.options(
        "/api/auth/login",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "Access-Control-Allow-Origin" not in preflight.headers
