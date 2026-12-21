import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from relay.domain.retry import RetryPolicy
from relay.models.assignment import JobAssignment
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.observability.metrics import record_job_submitted
from relay.schemas.jobs import JobCreate, JobOrder
from relay.services.clock import database_now
from relay.services.errors import (
    ConflictError,
    IdempotencyKeyConflictError,
    NotFoundError,
    QueueInactiveError,
)
from relay.services.state import apply_transition
from relay.services.webhooks import emit_webhook

_ACTIVE_RETRYABLE_STATES = {JobStatus.PENDING, JobStatus.QUEUED, JobStatus.RETRY_WAIT}


@dataclass(frozen=True)
class SubmissionResult:
    job: Job
    replayed: bool


def submission_fingerprint(data: JobCreate) -> str:
    canonical = json.dumps(
        data.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_job(data: JobCreate, queue: Queue) -> Job:
    """Create an unpersisted job using queue defaults.

    Callers own the transaction, status transition, and persistence.
    """

    retry_policy = data.retry_policy or RetryPolicy.model_validate(queue.default_retry_policy)
    timeout_seconds = (
        data.timeout_seconds if data.timeout_seconds is not None else queue.default_timeout_seconds
    )
    return Job(
        owner_id=queue.owner_id,
        name=data.name,
        task_type=data.task_type,
        queue_id=queue.id,
        external_reference_id=data.external_reference_id,
        payload=data.payload,
        job_metadata=data.metadata,
        priority=queue.default_priority if data.priority is None else data.priority,
        scheduled_at=data.scheduled_at,
        timeout_seconds=timeout_seconds,
        retry_policy=retry_policy.model_dump(mode="json"),
        attempt_count=0,
        idempotency_key=None,
        request_fingerprint=None,
        status=JobStatus.PENDING,
    )


class JobService:
    """Owns job submission, queries, cancellation, and lifecycle transitions.

    Write methods take the database row lock they need and commit exactly one
    unit of work. Read methods never commit.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def submit(self, data: JobCreate, *, owner_id: uuid.UUID | None = None) -> Job:
        return (await self.submit_idempotent(data, idempotency_key=None, owner_id=owner_id)).job

    async def submit_idempotent(
        self,
        data: JobCreate,
        *,
        idempotency_key: str | None,
        owner_id: uuid.UUID | None = None,
    ) -> SubmissionResult:
        owner_condition = (
            Job.owner_id.is_(None) if owner_id is None else Job.owner_id == owner_id
        )
        fingerprint = submission_fingerprint(data)
        if idempotency_key is not None:
            existing = await self.session.scalar(
                select(Job).where(Job.idempotency_key == idempotency_key, owner_condition)
            )
            if existing is not None:
                return self._replay(existing, fingerprint, idempotency_key)

        queue = await self.session.scalar(
            select(Queue).where(Queue.id == data.queue_id).with_for_update(read=True)
        )
        if queue is None or (owner_id is not None and queue.owner_id != owner_id):
            raise NotFoundError(f"Queue {data.queue_id} was not found.")
        if not queue.is_active:
            raise QueueInactiveError(f"Queue '{queue.name}' is inactive.")

        now = await database_now(self.session)
        job = build_job(data, queue)
        job.idempotency_key = idempotency_key
        job.request_fingerprint = fingerprint if idempotency_key else None
        self.session.add(job)

        try:
            await self.session.flush()

            if data.scheduled_at is None or data.scheduled_at <= now:
                apply_transition(job, JobStatus.QUEUED, at=now)

            await emit_webhook(
                self.session,
                "job.created",
                {
                    "job_id": str(job.id),
                    "queue_id": str(job.queue_id),
                    "task_type": job.task_type,
                    "status": job.status.value,
                },
                owner_id=job.owner_id,
            )
            record_job_submitted(queue.name, job.task_type)
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            if idempotency_key is not None:
                existing = await self.session.scalar(
                    select(Job).where(Job.idempotency_key == idempotency_key, owner_condition)
                )
                if existing is not None:
                    return self._replay(existing, fingerprint, idempotency_key)
            raise
        await self.session.refresh(job)
        return SubmissionResult(job=job, replayed=False)

    async def get(self, job_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Job:
        job = await self.session.get(Job, job_id)
        if job is None or (owner_id is not None and job.owner_id != owner_id):
            raise NotFoundError(f"Job {job_id} was not found.")
        return job

    async def list_jobs(
        self,
        *,
        status: JobStatus | None = None,
        queue_id: uuid.UUID | None = None,
        priority: int | None = None,
        worker_id: uuid.UUID | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
        order: JobOrder = JobOrder.CREATED_DESC,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[Job], int]:
        conditions = []
        if owner_id is not None:
            conditions.append(Job.owner_id == owner_id)
        if status is not None:
            conditions.append(Job.status == status)
        if queue_id is not None:
            conditions.append(Job.queue_id == queue_id)
        if priority is not None:
            conditions.append(Job.priority == priority)
        if worker_id is not None:
            conditions.append(
                exists(
                    select(1).where(
                        JobAssignment.job_id == Job.id,
                        JobAssignment.worker_id == worker_id,
                    )
                )
            )
        if created_after is not None:
            conditions.append(Job.created_at >= created_after)
        if created_before is not None:
            conditions.append(Job.created_at <= created_before)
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
        ordering: tuple[Any, ...]
        if order is JobOrder.PRIORITY:
            ordering = (Job.priority.desc(), Job.created_at.asc(), Job.id.asc())
        elif order is JobOrder.RETRY_DUE:
            ordering = (Job.next_retry_at.asc(), Job.id.asc())
        else:
            ordering = (Job.created_at.desc(), Job.id.desc())
        statement = select(Job).where(*conditions).order_by(*ordering).limit(limit).offset(offset)
        items = list((await self.session.scalars(statement)).all())
        return items, total or 0

    async def cancel(self, job_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Job:
        job = await self._lock(job_id, owner_id=owner_id)
        now = await database_now(self.session)

        if job.status is JobStatus.RUNNING:
            if job.cancel_requested_at is None:
                job.cancel_requested_at = now
                job.updated_at = now
            await self.session.commit()
            await self.session.refresh(job)
            return job

        apply_transition(job, JobStatus.CANCELLED, at=now)
        job.next_retry_at = None
        await emit_webhook(
            self.session,
            "job.cancelled",
            {"job_id": str(job.id), "status": job.status.value},
            owner_id=job.owner_id,
        )
        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def retry(self, job_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Job:
        original = await self._lock(job_id, owner_id=owner_id)
        if original.status not in {JobStatus.FAILED, JobStatus.CANCELLED}:
            raise ConflictError(
                f"Only FAILED or CANCELLED jobs can be retried, not {original.status.value}."
            )
        queue = await self.session.scalar(
            select(Queue).where(Queue.id == original.queue_id).with_for_update(read=True)
        )
        if queue is None:
            raise NotFoundError(f"Queue {original.queue_id} was not found.")
        if not queue.is_active:
            raise QueueInactiveError(f"Queue '{queue.name}' is inactive.")
        now = await database_now(self.session)
        job = Job(
            owner_id=original.owner_id,
            name=original.name,
            task_type=original.task_type,
            queue_id=original.queue_id,
            external_reference_id=original.external_reference_id,
            payload=original.payload,
            job_metadata=original.job_metadata,
            priority=original.priority,
            scheduled_at=None,
            timeout_seconds=original.timeout_seconds,
            retry_policy=original.retry_policy,
            attempt_count=0,
            replayed_from_job_id=original.id,
            status=JobStatus.PENDING,
        )
        self.session.add(job)
        await self.session.flush()
        apply_transition(job, JobStatus.QUEUED, at=now)
        await emit_webhook(
            self.session,
            "job.created",
            {
                "job_id": str(job.id),
                "queue_id": str(job.queue_id),
                "task_type": job.task_type,
                "status": job.status.value,
                "replayed_from_job_id": str(original.id),
            },
            owner_id=job.owner_id,
        )
        record_job_submitted(queue.name, job.task_type)
        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def update_retry_policy(
        self, job_id: uuid.UUID, policy: RetryPolicy, *, owner_id: uuid.UUID | None = None
    ) -> Job:
        job = await self._lock(job_id, owner_id=owner_id)
        if job.status not in _ACTIVE_RETRYABLE_STATES:
            raise ConflictError(
                f"Retry policy cannot be changed while the job is {job.status.value}."
            )
        job.retry_policy = policy.model_dump(mode="json")
        if job.status is JobStatus.RETRY_WAIT:
            now = await database_now(self.session)
            job.next_retry_at = now + timedelta(
                seconds=policy.delay_for_attempt(max(1, job.attempt_count))
            )
            job.updated_at = now
        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def start(self, job_id: uuid.UUID) -> Job:
        job = await self._lock(job_id)
        now = await database_now(self.session)
        apply_transition(job, JobStatus.RUNNING, at=now)
        job.attempt_count += 1
        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def complete(self, job_id: uuid.UUID, *, result: Any = None) -> Job:
        job = await self._lock(job_id)
        now = await database_now(self.session)
        apply_transition(job, JobStatus.COMPLETED, at=now)
        job.result = result
        job.next_retry_at = None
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
        now = await database_now(self.session)
        apply_transition(job, JobStatus.FAILED, at=now)
        job.error = error
        job.failure_reason = failure_reason
        job.next_retry_at = None
        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def _lock(self, job_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Job:
        job = await self.session.scalar(select(Job).where(Job.id == job_id).with_for_update())
        if job is None or (owner_id is not None and job.owner_id != owner_id):
            raise NotFoundError(f"Job {job_id} was not found.")
        return job

    def _replay(self, existing: Job, fingerprint: str, idempotency_key: str) -> SubmissionResult:
        if existing.request_fingerprint != fingerprint:
            raise IdempotencyKeyConflictError(idempotency_key)
        return SubmissionResult(job=existing, replayed=True)
