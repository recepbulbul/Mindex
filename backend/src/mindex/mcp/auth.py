"""Per-agent MCP credentials (NF3): a signed token that names exactly one agent.

The token is a JWT signed with the same key as user tokens (`MINDEX_JWT_SECRET`) but with
its own audience, so neither kind is accepted in place of the other. The agent's identity
comes from the token alone; no tool argument can change whose portfolio a call touches.

A token issued for a recorded experiment also names that experiment (`experiment` claim) and
is only accepted by the server of that experiment: the guest agent's slug is shared by every
experiment that lists it, so the slug alone would open all of them.
"""

import uuid
from collections.abc import Collection
from datetime import UTC, datetime, timedelta

import jwt
from mcp.server.auth.provider import AccessToken

from mindex.api.security import ALGORITHM, ISSUER, InvalidTokenError
from mindex.config import Settings

AUDIENCE = "mindex-mcp"


def issue_agent_token(
    settings: Settings, agent_id: str, ttl: timedelta, experiment_id: uuid.UUID | None = None
) -> str:
    now = datetime.now(UTC)
    payload = {"sub": agent_id, "aud": AUDIENCE, "iss": ISSUER, "iat": now, "exp": now + ttl}
    if experiment_id is not None:
        payload["experiment"] = str(experiment_id)
    return jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHM)


def decode_agent_token(
    settings: Settings, token: str, experiment_id: uuid.UUID | None = None
) -> tuple[str, int]:
    """The agent the token names and its expiry (epoch seconds). With `experiment_id` (the
    server of a recorded experiment) the token must have been issued for that experiment."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],  # pinned, as for user tokens
            issuer=ISSUER,
            audience=AUDIENCE,  # a user token has no audience and is refused here
            options={"require": ["sub", "aud", "exp", "iat", "iss"]},
        )
        if experiment_id is not None and payload.get("experiment") != str(experiment_id):
            raise InvalidTokenError("the token is not for this experiment")
        return str(payload["sub"]), int(payload["exp"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise InvalidTokenError(str(exc)) from exc


class AgentTokenVerifier:
    """The MCP SDK's `TokenVerifier`: valid tokens of this session's agents only (else 401)."""

    def __init__(
        self,
        settings: Settings,
        agent_ids: Collection[str],
        experiment_id: uuid.UUID | None = None,
    ) -> None:
        self._settings = settings
        self._agent_ids = agent_ids
        self._experiment_id = experiment_id

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            agent_id, expires_at = decode_agent_token(self._settings, token, self._experiment_id)
        except InvalidTokenError:
            return None
        if agent_id not in self._agent_ids:
            return None
        return AccessToken(token=token, client_id=agent_id, scopes=[], expires_at=expires_at)
