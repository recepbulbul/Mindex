"""`/auth`: register, log in and read the current user (F1)."""

from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from mindex.api.deps import (
    CurrentUser,
    RateLimiterDep,
    SessionDep,
    SettingsDep,
    client_address,
    too_many_requests,
)
from mindex.api.schemas import ApiErrorBody, LoginRequest, LoginResponse, RegisterRequest, UserOut
from mindex.api.security import (
    dummy_hash,
    hash_password,
    issue_token,
    needs_rehash,
    verify_password,
)
from mindex.db.models import User, UserRole

router = APIRouter(prefix="/auth", tags=["auth"])

BAD_CREDENTIALS = "E-posta veya parola hatalı."
EMAIL_TAKEN = "Bu e-posta ile kayıtlı bir hesap var."
LIMITED: dict[int | str, dict[str, Any]] = {
    status.HTTP_429_TOO_MANY_REQUESTS: {
        "model": ApiErrorBody,
        "description": "Çok fazla deneme (Retry-After saniye sonra tekrar denenebilir)",
    }
}


def _response(settings: SettingsDep, user: User) -> LoginResponse:
    return LoginResponse(
        token=issue_token(settings, user.id, user.role), user=UserOut.model_validate(user)
    )


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_409_CONFLICT: {"description": "E-posta kullanımda"}, **LIMITED},
)
def register(
    body: RegisterRequest,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    limiter: RateLimiterDep,
) -> LoginResponse:
    """Self-service sign-up always creates a `viewer`; researchers are created by an operator
    (`mindex create-user --role researcher`), so nobody can grant themselves write access."""
    # Before the hash: sign-ups cost Argon2 time and their 409 tells which e-mails exist.
    wait = limiter.hit(
        f"register:{client_address(request)}",
        settings.registrations_per_client,
        settings.rate_limit_window_seconds,
    )
    if wait:
        raise too_many_requests(wait)
    user = User(email=body.email, password_hash=hash_password(body.password), role=UserRole.VIEWER)
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, {"detail": EMAIL_TAKEN, "fields": {"email": EMAIL_TAKEN}}
        ) from None
    session.refresh(user)
    return _response(settings, user)


@router.post(
    "/login",
    responses={status.HTTP_401_UNAUTHORIZED: {"description": BAD_CREDENTIALS}, **LIMITED},
)
def login(
    body: LoginRequest,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    limiter: RateLimiterDep,
) -> LoginResponse:
    # Counted before the password is looked at, for known and unknown e-mails alike, so a
    # 429 says nothing about whether the account exists. Both keys are always counted.
    window = settings.rate_limit_window_seconds
    account = f"login-account:{body.email}"
    waits = (
        limiter.hit(
            f"login-client:{client_address(request)}", settings.login_attempts_per_client, window
        ),
        limiter.hit(account, settings.login_attempts_per_account, window),
    )
    if any(waits):
        raise too_many_requests(max(waits))
    user = session.scalar(select(User).where(User.email == body.email))
    if user is None:
        verify_password(dummy_hash(), body.password)  # same cost as a real check
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, BAD_CREDENTIALS)
    if not verify_password(user.password_hash, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, BAD_CREDENTIALS)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
        session.commit()
    limiter.reset(account)  # only failures count against the account
    return _response(settings, user)


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
