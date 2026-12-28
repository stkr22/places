"""The worker's loop: ask the app what is due, ask the provider, report back."""

import asyncio
import logging

import httpx
from prometheus_client import Counter
from pydantic import TypeAdapter

from places.schemas.provider import DuePlace
from places.worker.provider import Provider, ProviderUnavailableError

logger = logging.getLogger(__name__)

REQUESTS = Counter("places_provider_requests_total", "Requests to a provider", ["provider", "outcome"])
CHECKED = Counter("places_provider_checked_total", "Places checked", ["provider", "status"])

FIRST_BACKOFF_SECONDS = 60
MAX_BACKOFF_SECONDS = 60 * 60
_DUE = TypeAdapter(list[DuePlace])


async def run_provider(
    app: httpx.AsyncClient, provider: Provider, *, batch_size: int, pause: float, poll: float
) -> None:
    """Keep a provider's values up to date until cancelled."""
    failures = 0
    while True:
        try:
            worked = await run_batch(app, provider, batch_size)
            failures = 0
            await asyncio.sleep(pause if worked else poll)
        except ProviderUnavailableError as error:
            # Longer and longer: retrying quickly gets us blocked, and nobody is waiting.
            wait = max(error.retry_after, min(FIRST_BACKOFF_SECONDS * 2**failures, MAX_BACKOFF_SECONDS))
            failures = min(failures + 1, 10)
            logger.warning("%s is unavailable (%s), next try in %d s", provider.name, error, wait)
            await asyncio.sleep(wait)
        except httpx.HTTPError as error:
            logger.warning("The app doesn't answer properly (%s), next try in %d s", error, poll)
            await asyncio.sleep(poll)
        except Exception as error:
            # Outside data is full of surprises, and one of them must not end the updates for all places.
            failures = min(failures + 1, 10)
            wait = min(FIRST_BACKOFF_SECONDS * 2**failures, MAX_BACKOFF_SECONDS)
            logger.error("%s failed (%s), next try in %d s", provider.name, type(error).__name__, wait)
            await asyncio.sleep(wait)


async def run_batch(app: httpx.AsyncClient, provider: Provider, batch_size: int) -> bool:
    """Check the next few places. Returns whether there were any."""
    response = await app.get(f"/api/v1/worker/{provider.name}/due", params={"limit": batch_size})
    due = _DUE.validate_json(response.raise_for_status().content)
    if not due:
        return False
    try:
        reports = await provider.check(due)
    except ProviderUnavailableError:
        REQUESTS.labels(provider.name, "error").inc()
        raise
    REQUESTS.labels(provider.name, "ok").inc()
    for place in due:
        report = reports[place.id]
        answer = await app.put(f"/api/v1/worker/{provider.name}/places/{place.id}", json=report.model_dump(mode="json"))
        # Deleted in the meantime.
        if answer.status_code != httpx.codes.NOT_FOUND:
            answer.raise_for_status()
        CHECKED.labels(provider.name, report.status).inc()
        logger.info("%s: %s %s", provider.name, place.id, report.status)
    return True
