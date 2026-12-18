import asyncio

import structlog

from relay.core.config import settings
from relay.db.session import AsyncSessionLocal
from relay.services.workers import WorkerService

logger = structlog.get_logger()


async def worker_reaper_loop() -> None:
    while True:
        await asyncio.sleep(settings.worker_reaper_interval_seconds)
        try:
            async with AsyncSessionLocal() as session:
                summary = await WorkerService(session).reap()
            if (
                summary.workers_marked_unhealthy
                or summary.workers_marked_offline
                or summary.assignments_expired
            ):
                logger.info(
                    "worker_reaper",
                    workers_unhealthy=summary.workers_marked_unhealthy,
                    workers_offline=summary.workers_marked_offline,
                    assignments_expired=summary.assignments_expired,
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("worker_reaper_failed")
