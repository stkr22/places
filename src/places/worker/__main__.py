"""Entry point: python -m places.worker."""

import asyncio
import logging
import signal

import httpx
from prometheus_client import start_http_server

from places.worker.config import WorkerSettings
from places.worker.osm import OsmProvider
from places.worker.run import run_provider


async def main(settings: WorkerSettings) -> None:
    """Run all providers until the process is asked to stop."""
    contact = f" ({settings.PROVIDER_CONTACT})" if settings.PROVIDER_CONTACT else ""
    token = settings.PLACES_WORKER_TOKEN.get_secret_value()
    async with (
        httpx.AsyncClient(
            base_url=settings.PLACES_URL, headers={"Authorization": f"Bearer {token}"}, timeout=30
        ) as app,
        httpx.AsyncClient(headers={"User-Agent": f"places-worker{contact}"}) as outside,
    ):
        providers = [OsmProvider(outside, settings.OVERPASS_URL)]
        work = asyncio.gather(
            *(
                run_provider(
                    app,
                    provider,
                    batch_size=settings.BATCH_SIZE,
                    pause=settings.PAUSE_SECONDS,
                    poll=settings.POLL_SECONDS,
                )
                for provider in providers
            )
        )
        # As the first process of a container, Python ignores SIGTERM unless told otherwise.
        for name in (signal.SIGTERM, signal.SIGINT):
            asyncio.get_running_loop().add_signal_handler(name, work.cancel)
        try:
            await work
        except asyncio.CancelledError:
            logging.getLogger(__name__).info("Stopped")


if __name__ == "__main__":
    configuration = WorkerSettings()
    logging.basicConfig(level=configuration.LOG_LEVEL, format="%(asctime)s %(levelname)s %(message)s")
    # Its lines hold the full address of every request.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if configuration.METRICS_PORT:
        start_http_server(configuration.METRICS_PORT)
    asyncio.run(main(configuration))
