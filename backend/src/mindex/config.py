"""Typed application settings loaded from environment / `.env` (NF3: secrets live in .env)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
DEV_JWT_SECRET = "change-me"  # noqa: S105 (development placeholder, refused in production)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MINDEX_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    database_url: str = "postgresql+psycopg://mindex:mindex@127.0.0.1:5432/mindex"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: SecretStr = SecretStr(DEV_JWT_SECRET)
    jwt_ttl_minutes: int = Field(default=60, gt=0)

    # Rate limits (NF3), counted in this process per sliding window; 0 switches one off.
    rate_limit_window_seconds: int = Field(default=300, gt=0)
    login_attempts_per_account: int = Field(default=5, ge=0)  # failed log-ins per e-mail
    login_attempts_per_client: int = Field(default=20, ge=0)  # log-ins per client address
    registrations_per_client: int = Field(default=5, ge=0)
    mcp_requests_per_minute: int = Field(default=120, ge=0)  # per agent token
    # How long the runner waits each day for an MCP guest's order before the guest holds.
    mcp_order_timeout_seconds: float = Field(default=60.0, ge=0)

    llm_base_url: str = "http://localhost:8080/v1"
    llm_model: str = "qwen3.5-9b-q4_k_m"
    llm_timeout_seconds: float = Field(default=30.0, gt=0)
    llm_max_retries: int = Field(default=2, ge=0, le=2)  # proposal: <= 2 (attempts 1-3)
    # F3/NF5: the runner answers a request it has already sent from `llm_responses` instead of
    # asking the server again (services/llm_cache.py). Off: every call goes to the server.
    llm_response_cache: bool = True

    embedding_base_url: str = "http://localhost:8081/v1"  # second llama-server (--embedding)
    embedding_model: str = "Qwen/Qwen3-Embedding-0.6B"

    # Tracing (NF4): spans are exported only when the host and both keys are set (telemetry.py).
    langfuse_host: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")

    # Experiment runner (F2): prices come from the Parquet snapshot, never the exchange (NF5).
    snapshot_dir: Path = REPO_ROOT / "data" / "snapshots"
    # Live paper trading (F4): Binance's public market-data stream (no API key, no orders).
    binance_ws_url: str = "wss://stream.binance.com:9443"
    # Trained artefacts; unset means "not available on this machine" (see services/runner.py).
    ppo_model_dir: Path | None = None  # `mindex train-ppo` output (model.zip + manifest)
    regime_model_path: Path | None = None  # `mindex train-hmm` output; unset: "sideways"

    @model_validator(mode="after")
    def _strong_secret_outside_development(self) -> Self:
        # NF3: the public placeholder may only sign tokens on a developer's own machine
        # (`development` is the default and what .env.example ships). A `test` deployment
        # (CI, staging) must set its own key; production also needs 32+ characters.
        secret = self.jwt_secret.get_secret_value()
        if self.env != "development" and secret == DEV_JWT_SECRET:
            raise ValueError("MINDEX_JWT_SECRET must not be the development placeholder")
        if self.env == "production" and len(secret) < 32:
            raise ValueError("MINDEX_JWT_SECRET must be set to a random value of 32+ characters")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
