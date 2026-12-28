"""Application configuration loaded from environment variables.

All deployment-specific values come from the environment (Kubernetes Secret in
production, a .env file for local development; see .env.example) so the same
image runs everywhere.
"""

import os
from functools import lru_cache
from typing import Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Zitadel is only consulted at login, so this bounds how long an account removed
# there can keep using a session that renews itself.
SESSION_ABSOLUTE_MAX_AGE_SECONDS = 60 * 60 * 24 * 180


class Settings(BaseSettings):
    """Runtime configuration for the Places backend."""

    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore", hide_input_in_errors=True)

    # SQLite via aiosqlite. The four leading slashes denote an absolute path
    # (sqlite+aiosqlite:////data/places.db -> /data/places.db); use a relative
    # path for local dev. WAL mode and a busy timeout are set on connect (db.py).
    DATABASE_URL: str = "sqlite+aiosqlite:///./places.db"

    OIDC_ISSUER_URL: str = ""
    OIDC_CLIENT_ID: str = ""
    # Secrets are SecretStr so they never show up in a settings repr or a log line; read them with
    # .get_secret_value(). Validation errors would still quote them, hence hide_input_in_errors above.
    OIDC_CLIENT_SECRET: SecretStr = SecretStr("")
    OIDC_REDIRECT_URI: str = ""

    # Required, and at least 32 characters: it is the HS256 key for every
    # session cookie and API token (RFC 7518 wants a key no shorter than the
    # hash). Failing at startup beats a 500 on the first login.
    SESSION_SECRET_KEY: SecretStr = Field(min_length=32)
    # How long a browser stays signed in without being used. Use extends it, up to
    # SESSION_ABSOLUTE_MAX_AGE_SECONDS after login.
    SESSION_MAX_AGE_SECONDS: int = Field(default=60 * 60 * 24 * 30, ge=60, le=SESSION_ABSOLUTE_MAX_AGE_SECONDS)
    # Disable only for plain-http local development; cookies must be Secure behind TLS.
    SESSION_COOKIE_SECURE: bool = True

    # Local-only escape hatch: when true, GET /auth/dev-login provisions a demo
    # user and sets a session cookie without OIDC. MUST stay false in any
    # internet-reachable deployment; the endpoint 404s while disabled.
    DEV_AUTH_BYPASS: bool = False
    DEV_AUTH_EMAIL: str = "demo@example.com"
    DEV_AUTH_DISPLAY_NAME: str = "Demo User"

    # Shared with the worker, which has no user of its own. Without it, the app refuses the worker's routes.
    PLACES_WORKER_TOKEN: SecretStr | None = Field(default=None, min_length=32)

    FRONTEND_URL: str = "http://localhost:5173"

    # Directory of the built SPA to serve at /. Empty disables it (local dev runs
    # the Vite dev server instead); the production image sets it to /app/static.
    STATIC_DIR: str = ""

    # Where uploaded photos are stored. Belongs on the same volume, and in the same
    # backup, as the database.
    PHOTO_DIR: str = "./photos"

    # What the map shows until there are places or an earlier view: all of Europe by default.
    MAP_START_LAT: float = Field(default=50, ge=-90, le=90)
    MAP_START_LON: float = Field(default=10, ge=-180, le=180)
    MAP_START_ZOOM: float = Field(default=4, ge=0, le=20)

    # Own rating from which a place counts as "liked".
    LIKED_THRESHOLD: int = Field(default=4, ge=1, le=5)
    # For places whose address lookup gave no time zone, and for times without an offset.
    DEFAULT_TIMEZONE: str = "Europe/Berlin"

    # MCP endpoint of travel-time-mcp, e.g. http://travel-time-mcp:8000/mcp. Empty means
    # that "nearby" only offers a radius.
    TRAVEL_TIME_URL: str = ""
    TRAVEL_TIME_TOKEN: SecretStr = SecretStr("")
    # The first public transport search from a new spot needs four requests in a row there.
    TRAVEL_TIME_TIMEOUT_SECONDS: float = Field(default=20, gt=0)

    # Straight-line speeds that hardly anyone beats: even fast trains average less from station to station. They only
    # decide which places are worth asking about, and never say how long it takes. Lower ones send fewer places, but too
    # low ones hide places that are in reach. travel-time-mcp has limits of its own for all but public transport.
    TOP_SPEED_WALK_KMH: float = Field(default=8, gt=0, le=1000)
    TOP_SPEED_BIKE_KMH: float = Field(default=40, gt=0, le=1000)
    TOP_SPEED_CAR_KMH: float = Field(default=150, gt=0, le=1000)
    TOP_SPEED_TRANSIT_KMH: float = Field(default=200, gt=0, le=1000)

    # Address lookup. The usage policy asks for a way to reach the operator (a URL or an email
    # address) in the User-Agent. Empty by default: it identifies you to a public service, so
    # sending it is the operator's decision.
    GEOCODER_URL: str = "https://api.transitous.org/api/v1/geocode"
    GEOCODER_CONTACT: str = ""
    # Borders of cities and regions, from a Nominatim server. Same contact, same reason.
    BORDERS_URL: str = "https://nominatim.openstreetmap.org"

    LOG_LEVEL: str = "INFO"

    @field_validator("DEFAULT_TIMEZONE")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError(f"unknown time zone: {value}") from error
        return value

    @model_validator(mode="after")
    def _dev_bypass_stays_local(self) -> Self:
        # A configured identity provider or Secure cookies both mean a real
        # deployment, where the bypass would hand out sessions to anyone.
        if self.DEV_AUTH_BYPASS and (self.OIDC_ISSUER_URL or self.SESSION_COOKIE_SECURE):
            raise ValueError(
                "DEV_AUTH_BYPASS is for local development only: it requires SESSION_COOKIE_SECURE=false "
                "and no OIDC_ISSUER_URL"
            )
        return self


# Which dotenv file to read; set it empty to read none. Isolated runs (the e2e
# backend) need that: started from the repo root they would otherwise pick up a
# developer's .env, with its real OIDC settings.
ENV_FILE_VARIABLE = "PLACES_ENV_FILE"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached settings instance (env is read once per process)."""
    return Settings(_env_file=os.environ.get(ENV_FILE_VARIABLE, ".env") or None)
