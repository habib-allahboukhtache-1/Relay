import asyncio

import structlog

from relay.core.config import settings
from relay.db.session import AsyncSessionLocal
from relay.services.recovery import RecoveryService
from relay.services.retry_scheduler import RetryScheduler
from relay.services.scheduling import SchedulerService, ScheduleRunner
from relay.services.webhooks import WebhookDispatcher
from relay.services.workers import WorkerService
from relay.services.workflows import WorkflowOrchestrator

logger = structlog.get_logger()


async def worker_reaper_loop() -> None:
    while True:
        await asyncio.sleep(settings.worker_reaper_interval_seconds)
        try:
            async with AsyncSessionLocal() as session:
                workers = await WorkerService(session).reap_workers()
                recovery = await RecoveryService(session).recover()
                activated = await RetryScheduler(session).activate_due()
                delayed = await SchedulerService(session).activate_due_jobs()
                schedules = await ScheduleRunner(session).run_due()
                reconciled = await WorkflowOrchestrator(session).reconcile()
                webhooks_delivered = await WebhookDispatcher(session).dispatch_due()
            if (
                workers.workers_marked_unhealthy
                or workers.workers_marked_offline
                or recovery.expired_assignments
                or recovery.timed_out_assignments
                or recovery.retried_jobs
                or recovery.dead_lettered_jobs
                or recovery.cancelled_assignments
                or activated
                or delayed
                or schedules.jobs_created
                or reconciled
                or webhooks_delivered
            ):
                logger.info(
                    "reliability_maintenance",
                    workers_unhealthy=workers.workers_marked_unhealthy,
                    workers_offline=workers.workers_marked_offline,
                    assignments_expired=recovery.expired_assignments,
                    assignments_timed_out=recovery.timed_out_assignments,
                    jobs_retried=recovery.retried_jobs,
                    jobs_dead_lettered=recovery.dead_lettered_jobs,
                    assignments_cancelled=recovery.cancelled_assignments,
                    retries_activated=activated,
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("reliability_maintenance_failed")
