import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.core.config import settings
from relay.models.assignment import JobAssignment
from relay.models.assignment_status import AssignmentStatus
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.models.worker import Worker, worker_queue_subscriptions
from relay.models.worker_status import WorkerStatus
from relay.schemas.assignments import AssignmentComplete, AssignmentFailure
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
from relay.services.state import apply_transition
from relay.services.worker_state import apply_worker_status


@dataclass(frozen=True)
class ClaimResult:
    assignment: JobAssignment
    job: Job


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
        job = await self.session.scalar(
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

        if job is None:
            await self.session.commit()
            return None

        now = await database_now(self.session)
        apply_transition(job, JobStatus.RUNNING, at=now)
        assignment = JobAssignment(
            job_id=job.id,
            worker_id=worker.id,
            attempt_number=1,
            status=AssignmentStatus.ACTIVE,
            claimed_at=now,
            lease_expires_at=now + timedelta(seconds=settings.assignment_lease_seconds),
        )
        self.session.add(assignment)

        worker.active_jobs += 1
        worker.last_activity_at = now
        if worker.active_jobs >= worker.max_concurrency and worker.status is WorkerStatus.ONLINE:
            apply_worker_status(worker, WorkerStatus.BUSY, at=now)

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

        assignment.status = AssignmentStatus.COMPLETED
        assignment.finished_at = now
        assignment.result = data.result
        assignment.execution_metadata = data.execution_metadata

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

        apply_transition(job, JobStatus.FAILED, at=now)
        job.error = data.error
        job.failure_reason = data.failure_reason

        assignment.status = AssignmentStatus.FAILED
        assignment.finished_at = now
        assignment.error = data.error
        assignment.execution_metadata = data.execution_metadata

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
