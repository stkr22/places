"""What every provider module offers to the worker."""

import uuid
from collections.abc import Sequence
from typing import Protocol

from places.schemas.provider import DuePlace, ProviderReport


class ProviderUnavailableError(Exception):
    """The provider doesn't answer. Nothing is reported then, so the app keeps the values it has."""

    def __init__(self, reason: str, retry_after: float = 0) -> None:
        """Keep how long the provider asked to be left alone, in seconds."""
        super().__init__(reason)
        self.retry_after = retry_after


class Provider(Protocol):
    """A source of values. Adding one doesn't change the app."""

    name: str

    async def check(self, places: Sequence[DuePlace]) -> dict[uuid.UUID, ProviderReport]:
        """Find the entries of the places, and fetch their values. Raises ProviderUnavailableError."""
        ...
