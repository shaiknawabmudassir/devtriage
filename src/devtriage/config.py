"""Application configuration and frozen retry policy with .env + env-var support."""

from dataclasses import dataclass
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


@dataclass(frozen=True)
class RetryPolicy:
    """Immutable retry policy with bounded exponential backoff and jitter."""

    max_attempts: int = 3
    base_delay_sec: float = 0.5
    max_delay_sec: float = 4.0
    attempt_timeout_sec: float = 8.0


class Settings(BaseSettings):
    """Runtime configuration loaded from OS env vars first, then .env if present."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Reading & Dev-Notes Triage API"
    version: str = "0.4.0"
    service_name: str = "devtriage-api"

    # Local Ollama endpoint and model (use host.docker.internal from containers).
    ollama_url: str = "http://localhost:11434/api/generate"
    ollama_model: str = "qwen3:8"

    # Shared httpx connection pool and per-attempt timeout settings.
    connect_timeout_sec: float = Field(default=3.0, gt=0)
    ollama_timeout_sec: float = Field(default=8.0, gt=0)
    max_connections: int = Field(default=20, ge=1)
    max_keepalive_connections: int = Field(default=10, ge=0)

    # Retry policy settings (mapped to .env.example keys).
    retry_max_attempts: int = Field(default=3, ge=1, le=10)
    retry_base_delay_sec: float = Field(default=0.5, ge=0)
    retry_max_delay_sec: float = Field(default=4.0, ge=0)

    @property
    def retry_policy(self) -> RetryPolicy:
        """Return an immutable RetryPolicy derived from current settings."""
        return RetryPolicy(
            max_attempts=self.retry_max_attempts,
            base_delay_sec=self.retry_base_delay_sec,
            max_delay_sec=self.retry_max_delay_sec,
            attempt_timeout_sec=self.ollama_timeout_sec,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance for dependency injection."""
    return Settings()


settings = get_settings()