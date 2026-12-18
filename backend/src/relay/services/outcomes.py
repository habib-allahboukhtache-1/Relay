from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.domain.retry import RetryPolicy
from relay.models.assignment import JobAssignment
from relay.models.dead_letter import DeadLetterEntry
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.services.failures import FailureCategory, FailureRecord, cancelled_failure
from relay.services.state import apply_transition

_RETRYABLE_CATEGORIES = {
    FailureCategory.RETRYABLE,
    FailureCategory.TIMEOUT,
    FailureCategory.WORKER_LOST,
}


class JobOutcomeService:
    """Central retry/dead-letter decision point.

    Callers must already hold locks on the worker, assignment, and job rows.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def settle_failure(
        self,
        job: Job,
        assignment: JobAssignment,
        failure: FailureRecord,
        *,
        now: datetime,
    ) -> JobStatus:
        job.attempt_count = max(job.attempt_count, assignment.attempt_number)
        policy = RetryPolicy.model_validate(job.retry_policy)
        error = failure.as_error(
            attempt_number=assignment.attempt_number,
            worker_id=str(assignment.worker_id),
            at=now,
        )
        job.error = error
        job.failure_reason = failure.code
        assignment.error = error
        assignment.failure_reason = failure.code
        assignment.error_category = failure.category.value

        if job.cancel_requested_at is not None:
            apply_transition(job, JobStatus.CANCELLED, at=now)
            job.next_retry_at = None
            return job.status

        retryable = failure.retryable and failure.category in _RETRYABLE_CATEGORIES
        if retryable and job.attempt_count < policy.max_attempts:
            apply_transition(job, JobStatus.RETRY_WAIT, at=now)
            delay = policy.delay_for_attempt(job.attempt_count)
            job.next_retry_at = now + timedelta(seconds=delay)
            return job.status

        apply_transition(job, JobStatus.FAILED, at=now)
        job.next_retry_at = None
        await self._create_dead_letter(
            job,
            failure,
            now=now,
            reason=(
                "max_attempts_exceeded"
                if retryable and job.attempt_count >= policy.max_attempts
                else "non_retryable_failure"
            ),
        )
        return job.status

    async def settle_cancelled(
        self,
        job: Job,
        assignment: JobAssignment,
        *,
        now: datetime,
    ) -> None:
        failure = cancelled_failure()
        error = failure.as_error(
            attempt_number=assignment.attempt_number,
            worker_id=str(assignment.worker_id),
            at=now,
        )
        job.error = error
        job.failure_reason = failure.code
        job.next_retry_at = None
        assignment.error = error
        assignment.failure_reason = failure.code
        assignment.error_category = failure.category.value
        if job.status is JobStatus.RUNNING:
            apply_transition(job, JobStatus.CANCELLED, at=now)

    async def _create_dead_letter(
        self,
        job: Job,
        failure: FailureRecord,
        *,
        now: datetime,
        reason: str,
    ) -> None:
        exists = await self.session.scalar(
            select(DeadLetterEntry.id).where(DeadLetterEntry.job_id == job.id)
        )
        if exists is not None:
            return
        self.session.add(
            DeadLetterEntry(
                job_id=job.id,
                reason=reason,
                final_failure_reason=failure.code,
                error_category=failure.category.value,
                dead_lettered_at=now,
            )
        )
