from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.assignment import JobAssignment
from relay.models.assignment_status import AssignmentStatus
from relay.models.dead_letter import DeadLetterEntry
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.worker import Worker
from relay.models.worker_status import WorkerStatus
from relay.services.clock import database_now
from relay.services.failures import (
    execution_timeout_failure,
    worker_lost_failure,
)
from relay.services.orchestration import handle_job_terminal
from relay.services.outcomes import JobOutcomeService
from relay.services.webhooks import emit_webhook


@dataclass
class RecoverySummary:
    expired_assignments: int = 0
    timed_out_assignments: int = 0
    retried_jobs: int = 0
    dead_lettered_jobs: int = 0
    cancelled_assignments: int = 0


@dataclass(frozen=True)
class RecoveryStatus:
    retry_wait_jobs: int
    active_assignments: int
    expired_active_assignments: int
    overdue_active_assignments: int
    dead_letter_entries: int
    unhealthy_workers: int
    offline_workers: int


class RecoveryService:
    """Recovers assignments whose lease or execution deadline has elapsed.

    Safe to run repeatedly and from multiple processes: worker rows are locked
    first, matching the report path, and assignments are skipped when another
    transaction owns them.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def recover(self, *, limit: int = 100) -> RecoverySummary:
        now = await database_now(self.session)
        summary = RecoverySummary()
        assignment_ids = list(
            (
                await self.session.scalars(
                    select(JobAssignment.id)
                    .where(
                        JobAssignment.status == AssignmentStatus.ACTIVE,
                        or_(
                            JobAssignment.lease_expires_at < now,
                            and_(
                                JobAssignment.deadline_at.is_not(None),
                                JobAssignment.deadline_at < now,
                            ),
                        ),
                    )
                    .order_by(JobAssignment.lease_expires_at.asc())
                    .limit(limit)
                )
            ).all()
        )
        for assignment_id in assignment_ids:
            await self._recover_one(assignment_id, now, summary)
        return summary

    async def inspect(self, *, owner_id: UUID | None = None) -> RecoveryStatus:
        now = await database_now(self.session)

        async def count(statement: Any) -> int:
            return int(await self.session.scalar(statement) or 0)

        def assignment_scope(statement: Any) -> Any:
            if owner_id is not None:
                statement = statement.join(Job, Job.id == JobAssignment.job_id).where(
                    Job.owner_id == owner_id
                )
            return statement

        retry_statement = (
            select(func.count())
            .select_from(Job)
            .where(Job.status == JobStatus.RETRY_WAIT)
        )
        dead_letter_statement = select(func.count()).select_from(DeadLetterEntry)
        unhealthy_statement = (
            select(func.count()).select_from(Worker).where(Worker.status == WorkerStatus.UNHEALTHY)
        )
        offline_statement = (
            select(func.count()).select_from(Worker).where(Worker.status == WorkerStatus.OFFLINE)
        )
        if owner_id is not None:
            retry_statement = retry_statement.where(Job.owner_id == owner_id)
            dead_letter_statement = dead_letter_statement.join(
                Job, DeadLetterEntry.job_id == Job.id
            ).where(Job.owner_id == owner_id)
            unhealthy_statement = unhealthy_statement.where(Worker.owner_id == owner_id)
            offline_statement = offline_statement.where(Worker.owner_id == owner_id)

        return RecoveryStatus(
            retry_wait_jobs=await count(retry_statement),
            active_assignments=await count(
                assignment_scope(
                    select(func.count())
                    .select_from(JobAssignment)
                    .where(JobAssignment.status == AssignmentStatus.ACTIVE)
                )
            ),
            expired_active_assignments=await count(
                assignment_scope(
                    select(func.count())
                    .select_from(JobAssignment)
                    .where(
                        JobAssignment.status == AssignmentStatus.ACTIVE,
                        JobAssignment.lease_expires_at < now,
                    )
                )
            ),
            overdue_active_assignments=await count(
                assignment_scope(
                    select(func.count())
                    .select_from(JobAssignment)
                    .where(
                        JobAssignment.status == AssignmentStatus.ACTIVE,
                        JobAssignment.deadline_at.is_not(None),
                        JobAssignment.deadline_at < now,
                    )
                )
            ),
            dead_letter_entries=await count(dead_letter_statement),
            unhealthy_workers=await count(unhealthy_statement),
            offline_workers=await count(offline_statement),
        )

    async def _recover_one(
        self,
        assignment_id: UUID,
        now: datetime,
        summary: RecoverySummary,
    ) -> None:
        worker_id = await self.session.scalar(
            select(JobAssignment.worker_id).where(JobAssignment.id == assignment_id)
        )
        if worker_id is None:
            await self.session.commit()
            return

        worker = await self.session.scalar(
            select(Worker).where(Worker.id == worker_id).with_for_update()
        )
        assignment = await self.session.scalar(
            select(JobAssignment)
            .where(
                JobAssignment.id == assignment_id,
                JobAssignment.status == AssignmentStatus.ACTIVE,
                or_(
                    JobAssignment.lease_expires_at < now,
                    and_(
                        JobAssignment.deadline_at.is_not(None),
                        JobAssignment.deadline_at < now,
                    ),
                ),
            )
            .with_for_update(skip_locked=True)
        )
        if assignment is None:
            await self.session.commit()
            return

        job = await self.session.scalar(
            select(Job).where(Job.id == assignment.job_id).with_for_update()
        )
        timed_out = assignment.deadline_at is not None and assignment.deadline_at < now

        if job is not None and job.status is JobStatus.RUNNING:
            if job.cancel_requested_at is not None:
                await JobOutcomeService(self.session).settle_cancelled(job, assignment, now=now)
                assignment.status = AssignmentStatus.CANCELLED
                summary.cancelled_assignments += 1
            else:
                failure = execution_timeout_failure() if timed_out else worker_lost_failure()
                outcome = await JobOutcomeService(self.session).settle_failure(
                    job, assignment, failure, now=now
                )
                assignment.status = (
                    AssignmentStatus.TIMED_OUT if timed_out else AssignmentStatus.EXPIRED
                )
                if timed_out:
                    summary.timed_out_assignments += 1
                else:
                    summary.expired_assignments += 1
                if outcome is JobStatus.RETRY_WAIT:
                    summary.retried_jobs += 1
                elif outcome is JobStatus.FAILED:
                    summary.dead_lettered_jobs += 1
        else:
            assignment.status = (
                AssignmentStatus.TIMED_OUT if timed_out else AssignmentStatus.EXPIRED
            )
            if timed_out:
                summary.timed_out_assignments += 1
            else:
                summary.expired_assignments += 1

        assignment.finished_at = now
        assignment.duration_ms = max(0, int((now - assignment.claimed_at).total_seconds() * 1000))

        if worker is not None:
            worker.active_jobs = max(0, worker.active_jobs - 1)
            worker.last_activity_at = now

        if job is not None:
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
                    "worker_id": str(assignment.worker_id),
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
                    {"job_id": str(job.id), "failure_reason": job.failure_reason},
                    owner_id=job.owner_id,
                )
            await handle_job_terminal(self.session, job, now=now)
        await self.session.commit()
