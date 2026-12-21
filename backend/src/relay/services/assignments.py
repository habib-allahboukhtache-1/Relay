import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.core.config import settings
from relay.models.assignment import JobAssignment
from relay.models.assignment_status import AssignmentStatus
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.models.worker import Worker, worker_queue_subscriptions
from relay.models.worker_status import WorkerStatus
from relay.observability.metrics import (
    record_job_cancelled,
    record_job_completed,
    record_job_dead_lettered,
    record_job_failed,
    record_job_retried,
    record_job_started,
)
from relay.schemas.assignments import (
    AssignmentCancellation,
    AssignmentComplete,
    AssignmentFailure,
)
from relay.services.clock import database_now
from relay.services.errors import (
    AssignmentNotActiveError,
    AssignmentNotFoundError,
    AssignmentOwnershipError,
    InvalidFencingTokenError,
    NotFoundError,
    WorkerAtCapacityError,
    WorkerNotEligibleError,
)
from relay.services.failures import FailureCategory, FailureRecord
from relay.services.job_logs import JobLogService
from relay.services.orchestration import handle_job_terminal
from relay.services.outcomes import JobOutcomeService
from relay.services.queue_names import queue_name
from relay.services.state import apply_transition
from relay.services.webhooks import emit_webhook
from relay.services.worker_state import apply_worker_status


@dataclass(frozen=True)
class ClaimResult:
    assignment: JobAssignment
    job: Job


def _duration_ms(start: datetime, end: datetime) -> int:
    return max(0, int((end - start).total_seconds() * 1000))


class AssignmentService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def claim(self, worker_id: uuid.UUID) -> ClaimResult | None:
        worker = await self._lock_worker(worker_id)

        if worker.draining_requested or worker.status is WorkerStatus.DRAINING:
            raise WorkerNotEligibleError("The worker is draining and cannot claim new jobs.")
        if worker.status not in {WorkerStatus.ONLINE, WorkerStatus.BUSY}:
            raise WorkerNotEligibleError(
                f"The worker is {worker.status.value} and cannot claim jobs."
            )
        if worker.active_jobs >= worker.max_concurrency:
            raise WorkerAtCapacityError(
                f"The worker already runs {worker.active_jobs} of "
                f"{worker.max_concurrency} allowed jobs."
            )

        subscribed_queues = select(worker_queue_subscriptions.c.queue_id).where(
            worker_queue_subscriptions.c.worker_id == worker.id
        )
        job_statement = (
            select(Job)
            .join(Queue, Queue.id == Job.queue_id)
            .where(
                Job.status == JobStatus.QUEUED,
                Queue.is_active.is_(True),
                Job.queue_id.in_(subscribed_queues),
            )
            .order_by(Job.priority.desc(), Job.created_at.asc(), Job.id.asc())
            .with_for_update(skip_locked=True, of=Job)
            .limit(1)
        )
        if worker.owner_id is not None:
            # Defense in depth: an owned worker only ever claims its own
            # owner's jobs, even if subscriptions were misconfigured.
            job_statement = job_statement.where(Job.owner_id == worker.owner_id)
        job = await self.session.scalar(job_statement)

        if job is None:
            await self.session.commit()
            return None

        now = await database_now(self.session)
        apply_transition(job, JobStatus.RUNNING, at=now)
        job.attempt_count += 1
        assignment = JobAssignment(
            job_id=job.id,
            worker_id=worker.id,
            attempt_number=job.attempt_count,
            status=AssignmentStatus.ACTIVE,
            claimed_at=now,
            lease_expires_at=now + timedelta(seconds=settings.assignment_lease_seconds),
            deadline_at=(
                now + timedelta(seconds=job.timeout_seconds)
                if job.timeout_seconds is not None
                else None
            ),
        )
        self.session.add(assignment)

        worker.active_jobs += 1
        worker.last_activity_at = now
        if worker.active_jobs >= worker.max_concurrency and worker.status is WorkerStatus.ONLINE:
            apply_worker_status(worker, WorkerStatus.BUSY, at=now)

        await emit_webhook(
            self.session,
            "job.started",
            {
                "job_id": str(job.id),
                "assignment_id": str(assignment.id),
                "worker_id": str(worker.id),
                "attempt_number": assignment.attempt_number,
            },
            owner_id=job.owner_id,
        )
        record_job_started(
            await queue_name(self.session, job.queue_id),
            job.task_type,
            (now - job.created_at).total_seconds(),
        )
        JobLogService(self.session).record_system(
            job_id=job.id,
            assignment_id=assignment.id,
            worker_id=worker.id,
            level="INFO",
            message="Job claimed",
            context={
                "attempt_number": assignment.attempt_number,
                "worker_name": worker.name,
            },
        )
        await self.session.commit()
        await self.session.refresh(assignment)
        await self.session.refresh(job)
        return ClaimResult(assignment=assignment, job=job)

    async def complete(
        self,
        worker_id: uuid.UUID,
        assignment_id: uuid.UUID,
        data: AssignmentComplete,
    ) -> tuple[JobAssignment, Job]:
        worker, assignment, job = await self._lock_report(
            worker_id, assignment_id, data.fencing_token
        )
        now = await database_now(self.session)

        apply_transition(job, JobStatus.COMPLETED, at=now)
        job.result = data.result
        job.error = None
        job.failure_reason = None
        job.next_retry_at = None
        job.cancel_requested_at = None

        assignment.status = AssignmentStatus.COMPLETED
        assignment.finished_at = now
        assignment.duration_ms = _duration_ms(assignment.claimed_at, now)
        assignment.result = data.result
        assignment.execution_metadata = data.execution_metadata

        await emit_webhook(
            self.session,
            "job.completed",
            {
                "job_id": str(job.id),
                "assignment_id": str(assignment.id),
                "worker_id": str(worker.id),
                "attempt_number": assignment.attempt_number,
                "duration_ms": assignment.duration_ms,
            },
            owner_id=job.owner_id,
        )
        record_job_completed(
            await queue_name(self.session, job.queue_id),
            job.task_type,
            (assignment.duration_ms or 0) / 1000,
        )
        JobLogService(self.session).record_system(
            job_id=job.id,
            assignment_id=assignment.id,
            worker_id=worker.id,
            level="INFO",
            message="Attempt completed",
            context={"attempt_number": assignment.attempt_number},
        )
        await handle_job_terminal(self.session, job, now=now)
        self._release_capacity(worker, at=now)
        await self.session.commit()
        await self.session.refresh(assignment)
        await self.session.refresh(job)
        return assignment, job

    async def fail(
        self,
        worker_id: uuid.UUID,
        assignment_id: uuid.UUID,
        data: AssignmentFailure,
    ) -> tuple[JobAssignment, Job]:
        worker, assignment, job = await self._lock_report(
            worker_id, assignment_id, data.fencing_token
        )
        now = await database_now(self.session)

        failure = FailureRecord(
            category=(
                FailureCategory.TIMEOUT
                if data.timed_out
                else FailureCategory.RETRYABLE
                if data.retryable
                else FailureCategory.PERMANENT
            ),
            code=data.code,
            message=data.message,
            error_type=data.error_type,
            retryable=data.retryable,
            details=data.details,
        )
        await JobOutcomeService(self.session).settle_failure(job, assignment, failure, now=now)

        assignment.status = AssignmentStatus.FAILED
        assignment.finished_at = now
        assignment.duration_ms = _duration_ms(assignment.claimed_at, now)
        assignment.execution_metadata = data.execution_metadata

        event_type = (
            "job.retry_scheduled"
            if job.status is JobStatus.RETRY_WAIT
            else "job.cancelled"
            if job.status is JobStatus.CANCELLED
            else "job.failed"
        )
        await emit_webhook(
            self.session,
            event_type,
            {
                "job_id": str(job.id),
                "assignment_id": str(assignment.id),
                "worker_id": str(worker.id),
                "attempt_number": assignment.attempt_number,
                "status": job.status.value,
                "failure_reason": job.failure_reason,
            },
            owner_id=job.owner_id,
        )
        if job.status is JobStatus.FAILED:
            await emit_webhook(
                self.session,
                "job.dead_lettered",
                {
                    "job_id": str(job.id),
                    "failure_reason": job.failure_reason,
                },
                owner_id=job.owner_id,
            )
        queue_label = await queue_name(self.session, job.queue_id)
        record_job_failed(
            queue_label,
            job.task_type,
            assignment.error_category or "UNKNOWN",
            (assignment.duration_ms or 0) / 1000,
        )
        if job.status is JobStatus.RETRY_WAIT:
            record_job_retried(queue_label, job.task_type)
        elif job.status is JobStatus.FAILED:
            record_job_dead_lettered(queue_label, job.failure_reason or "unknown")
        elif job.status is JobStatus.CANCELLED:
            record_job_cancelled(queue_label)
        JobLogService(self.session).record_system(
            job_id=job.id,
            assignment_id=assignment.id,
            worker_id=worker.id,
            level="ERROR" if job.status is JobStatus.FAILED else "WARNING",
            message=f"Attempt failed: {job.failure_reason or data.code}",
            context={
                "attempt_number": assignment.attempt_number,
                "resulting_job_status": job.status.value,
                "error_category": assignment.error_category,
                "retry_at": job.next_retry_at.isoformat() if job.next_retry_at else None,
            },
        )
        await handle_job_terminal(self.session, job, now=now)
        self._release_capacity(worker, at=now)
        await self.session.commit()
        await self.session.refresh(assignment)
        await self.session.refresh(job)
        return assignment, job

    async def cancel(
        self,
        worker_id: uuid.UUID,
        assignment_id: uuid.UUID,
        data: AssignmentCancellation,
    ) -> tuple[JobAssignment, Job]:
        worker, assignment, job = await self._lock_report(
            worker_id, assignment_id, data.fencing_token
        )
        now = await database_now(self.session)

        await JobOutcomeService(self.session).settle_cancelled(job, assignment, now=now)
        assignment.status = AssignmentStatus.CANCELLED
        assignment.finished_at = now
        assignment.duration_ms = _duration_ms(assignment.claimed_at, now)
        assignment.execution_metadata = data.execution_metadata

        await emit_webhook(
            self.session,
            "job.cancelled",
            {
                "job_id": str(job.id),
                "assignment_id": str(assignment.id),
                "worker_id": str(worker.id),
                "attempt_number": assignment.attempt_number,
            },
            owner_id=job.owner_id,
        )
        record_job_cancelled(await queue_name(self.session, job.queue_id))
        JobLogService(self.session).record_system(
            job_id=job.id,
            assignment_id=assignment.id,
            worker_id=worker.id,
            level="WARNING",
            message="Job cancelled by worker report",
            context={"attempt_number": assignment.attempt_number},
        )
        await handle_job_terminal(self.session, job, now=now)
        self._release_capacity(worker, at=now)
        await self.session.commit()
        await self.session.refresh(assignment)
        await self.session.refresh(job)
        return assignment, job

    async def list_for_worker(
        self,
        worker_id: uuid.UUID,
        *,
        status: AssignmentStatus | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[JobAssignment], int]:
        if await self.session.get(Worker, worker_id) is None:
            raise NotFoundError(f"Worker {worker_id} was not found.")

        conditions = [JobAssignment.worker_id == worker_id]
        if status is not None:
            conditions.append(JobAssignment.status == status)
        total = await self.session.scalar(
            select(func.count()).select_from(JobAssignment).where(*conditions)
        )
        assignments = list(
            (
                await self.session.scalars(
                    select(JobAssignment)
                    .where(*conditions)
                    .order_by(JobAssignment.claimed_at.desc(), JobAssignment.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return assignments, total or 0

    async def list_all(
        self,
        *,
        status: AssignmentStatus | None = None,
        worker_id: uuid.UUID | None = None,
        job_id: uuid.UUID | None = None,
        job_ids: list[uuid.UUID] | None = None,
        limit: int = 20,
        offset: int = 0,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[JobAssignment], int]:
        conditions: list[ColumnElement[bool]] = []
        if owner_id is not None:
            conditions.append(
                JobAssignment.job_id.in_(select(Job.id).where(Job.owner_id == owner_id))
            )
        if status is not None:
            conditions.append(JobAssignment.status == status)
        if worker_id is not None:
            conditions.append(JobAssignment.worker_id == worker_id)
        if job_id is not None:
            conditions.append(JobAssignment.job_id == job_id)
        if job_ids:
            conditions.append(JobAssignment.job_id.in_(job_ids))
        total = await self.session.scalar(
            select(func.count()).select_from(JobAssignment).where(*conditions)
        )
        assignments = list(
            (
                await self.session.scalars(
                    select(JobAssignment)
                    .where(*conditions)
                    .order_by(JobAssignment.claimed_at.desc(), JobAssignment.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return assignments, total or 0

    async def list_for_job(
        self,
        job_id: uuid.UUID,
        *,
        status: AssignmentStatus | None = None,
        limit: int = 20,
        offset: int = 0,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[JobAssignment], int]:
        job = await self.session.get(Job, job_id)
        if job is None or (owner_id is not None and job.owner_id != owner_id):
            raise NotFoundError(f"Job {job_id} was not found.")
        conditions = [JobAssignment.job_id == job_id]
        if status is not None:
            conditions.append(JobAssignment.status == status)
        total = await self.session.scalar(
            select(func.count()).select_from(JobAssignment).where(*conditions)
        )
        assignments = list(
            (
                await self.session.scalars(
                    select(JobAssignment)
                    .where(*conditions)
                    .order_by(JobAssignment.attempt_number.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return assignments, total or 0

    async def get_attempt(self, job_id: uuid.UUID, assignment_id: uuid.UUID) -> JobAssignment:
        assignment = await self.session.scalar(
            select(JobAssignment).where(
                JobAssignment.id == assignment_id,
                JobAssignment.job_id == job_id,
            )
        )
        if assignment is None:
            raise AssignmentNotFoundError(f"Assignment {assignment_id} was not found.")
        return assignment

    async def _lock_worker(self, worker_id: uuid.UUID) -> Worker:
        worker = await self.session.scalar(
            select(Worker).where(Worker.id == worker_id).with_for_update()
        )
        if worker is None:
            raise NotFoundError(f"Worker {worker_id} was not found.")
        return worker

    async def _lock_report(
        self,
        worker_id: uuid.UUID,
        assignment_id: uuid.UUID,
        fencing_token: uuid.UUID,
    ) -> tuple[Worker, JobAssignment, Job]:
        worker = await self._lock_worker(worker_id)
        assignment = await self.session.scalar(
            select(JobAssignment).where(JobAssignment.id == assignment_id).with_for_update()
        )
        if assignment is None:
            raise AssignmentNotFoundError(f"Assignment {assignment_id} was not found.")
        if assignment.worker_id != worker.id:
            raise AssignmentOwnershipError(assignment_id)
        if assignment.status is not AssignmentStatus.ACTIVE:
            raise AssignmentNotActiveError(assignment_id, assignment.status.value)
        if assignment.fencing_token != fencing_token:
            raise InvalidFencingTokenError(assignment_id)

        job = await self.session.scalar(
            select(Job).where(Job.id == assignment.job_id).with_for_update()
        )
        if job is None:
            raise RuntimeError(f"Assignment {assignment_id} references a missing job.")
        return worker, assignment, job

    def _release_capacity(self, worker: Worker, *, at: datetime) -> None:
        worker.active_jobs = max(0, worker.active_jobs - 1)
        worker.last_activity_at = at
        if worker.status is WorkerStatus.BUSY and worker.active_jobs < worker.max_concurrency:
            apply_worker_status(worker, WorkerStatus.ONLINE, at=at)
