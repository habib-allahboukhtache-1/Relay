from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.services.clock import database_now
from relay.services.state import apply_transition


class RetryScheduler:
    """Activates due retries from authoritative PostgreSQL state.

    Safe to run from multiple processes through ``SKIP LOCKED``.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def activate_due(self, *, limit: int = 100) -> int:
        now = await database_now(self.session)
        jobs = list(
            (
                await self.session.scalars(
                    select(Job)
                    .where(
                        Job.status == JobStatus.RETRY_WAIT,
                        (Job.next_retry_at.is_(None)) | (Job.next_retry_at <= now),
                    )
                    .order_by(Job.next_retry_at.asc().nulls_first(), Job.id.asc())
                    .limit(limit)
                    .with_for_update(skip_locked=True)
                )
            ).all()
        )
        for job in jobs:
            if job.cancel_requested_at is not None:
                apply_transition(job, JobStatus.CANCELLED, at=now)
            else:
                apply_transition(job, JobStatus.QUEUED, at=now)
            job.next_retry_at = None

        await self.session.commit()
        return len(jobs)
