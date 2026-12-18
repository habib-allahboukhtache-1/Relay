import uuid
from datetime import datetime
from typing import Any, cast

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.schemas.jobs import JobCreate, JobOrder
from relay.services.errors import (
    NotFoundError,
    QueueInactiveError,
    RunningJobCancellationError,
)
from relay.services.state import apply_transition


class JobService:
    """Owns job submission, queries, cancellation, and lifecycle transitions.

    Write methods take the database row lock they need and commit exactly one
    unit of work. Read methods never commit.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def submit(self, data: JobCreate) -> Job:
        queue = await self.session.scalar(
            select(Queue).where(Queue.id == data.queue_id).with_for_update(read=True)
        )
        if queue is None:
            raise NotFoundError(f"Queue {data.queue_id} was not found.")
        if not queue.is_active:
            raise QueueInactiveError(f"Queue '{queue.name}' is inactive.")

        now = await self._database_now()
        priority = queue.default_priority if data.priority is None else data.priority
        job = Job(
            name=data.name,
            task_type=data.task_type,
            queue_id=queue.id,
            external_reference_id=data.external_reference_id,
            payload=data.payload,
            job_metadata=data.metadata,
            priority=priority,
            scheduled_at=data.scheduled_at,
            timeout_seconds=data.timeout_seconds,
            status=JobStatus.PENDING,
        )
        self.session.add(job)
        await self.session.flush()

        if data.scheduled_at is None or data.scheduled_at <= now:
            apply_transition(job, JobStatus.QUEUED, at=now)

        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def get(self, job_id: uuid.UUID) -> Job:
        job = await self.session.get(Job, job_id)
        if job is None:
            raise NotFoundError(f"Job {job_id} was not found.")
        return job

    async def list_jobs(
        self,
        *,
        status: JobStatus | None = None,
        queue_id: uuid.UUID | None = None,
        priority: int | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
        order: JobOrder = JobOrder.CREATED_DESC,
    ) -> tuple[list[Job], int]:
        conditions = []
        if status is not None:
            conditions.append(Job.status == status)
        if queue_id is not None:
            conditions.append(Job.queue_id == queue_id)
        if priority is not None:
            conditions.append(Job.priority == priority)
        if search:
            escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            conditions.append(
                or_(
                    Job.name.ilike(pattern, escape="\\"),
                    Job.task_type.ilike(pattern, escape="\\"),
                    Job.external_reference_id.ilike(pattern, escape="\\"),
                )
            )

        total = await self.session.scalar(select(func.count()).select_from(Job).where(*conditions))
        ordering = (
            (Job.priority.desc(), Job.created_at.asc(), Job.id.asc())
            if order is JobOrder.PRIORITY
            else (Job.created_at.desc(), Job.id.desc())
        )
        statement = select(Job).where(*conditions).order_by(*ordering).limit(limit).offset(offset)
        items = list((await self.session.scalars(statement)).all())
        return items, total or 0

    async def cancel(self, job_id: uuid.UUID) -> Job:
        job = await self._lock(job_id)
        if job.status is JobStatus.RUNNING:
            raise RunningJobCancellationError(job_id)
        now = await self._database_now()
        apply_transition(job, JobStatus.CANCELLED, at=now)
        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def start(self, job_id: uuid.UUID) -> Job:
        job = await self._lock(job_id)
        now = await self._database_now()
        apply_transition(job, JobStatus.RUNNING, at=now)
        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def complete(self, job_id: uuid.UUID, *, result: Any = None) -> Job:
        job = await self._lock(job_id)
        now = await self._database_now()
        apply_transition(job, JobStatus.COMPLETED, at=now)
        job.result = result
        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def fail(
        self,
        job_id: uuid.UUID,
        *,
        error: dict[str, Any] | None = None,
        failure_reason: str = "execution_failed",
    ) -> Job:
        job = await self._lock(job_id)
        now = await self._database_now()
        apply_transition(job, JobStatus.FAILED, at=now)
        job.error = error
        job.failure_reason = failure_reason
        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def _lock(self, job_id: uuid.UUID) -> Job:
        job = await self.session.scalar(select(Job).where(Job.id == job_id).with_for_update())
        if job is None:
            raise NotFoundError(f"Job {job_id} was not found.")
        return job

    async def _database_now(self) -> datetime:
        now = await self.session.scalar(select(func.now()))
        if now is None:
            raise RuntimeError("The database did not return its current time.")
        return cast(datetime, now)
