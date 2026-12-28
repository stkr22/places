"""Settings of the worker. It has its own, because it must not need the app's secrets."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    """Runtime configuration for the worker."""

    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore", hide_input_in_errors=True)

    # Where the app answers, e.g. http://places:8000, and the secret that both share.
    PLACES_URL: str = "http://localhost:8000"
    PLACES_WORKER_TOKEN: SecretStr = Field(min_length=32)

    # Public servers are often overloaded, hence a setting. The main one (overpass-api.de) asks apps to stay away.
    OVERPASS_URL: str = "https://overpass.private.coffee/api/interpreter"
    # A URL or email address for the operators of these servers. Empty by default, because it identifies you.
    PROVIDER_CONTACT: str = ""

    # Places per request and the pause between requests. Nobody waits for the answers, so be gentle.
    BATCH_SIZE: int = Field(default=5, ge=1, le=20)
    PAUSE_SECONDS: float = Field(default=10, ge=1)
    # How often to ask the app for new places when there is nothing to do.
    POLL_SECONDS: float = Field(default=60, ge=5)

    # Port for Prometheus metrics; 0 turns them off.
    METRICS_PORT: int = Field(default=9100, ge=0, le=65535)
    LOG_LEVEL: str = "INFO"
