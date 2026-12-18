from collections.abc import Mapping
from datetime import datetime
from types import MappingProxyType

from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.services.errors import InvalidJobTransitionError

ALLOWED_TRANSITIONS: Mapping[JobStatus, frozenset[JobStatus]] = MappingProxyType(
    {
        JobStatus.PENDING: frozenset({JobStatus.QUEUED, JobStatus.FAILED, JobStatus.CANCELLED}),
        JobStatus.QUEUED: frozenset({JobStatus.RUNNING, JobStatus.PENDING, JobStatus.CANCELLED}),
        JobStatus.RUNNING: frozenset(
            {
                JobStatus.COMPLETED,
                JobStatus.FAILED,
                JobStatus.RETRY_WAIT,
                JobStatus.CANCELLED,
            }
        ),
        JobStatus.RETRY_WAIT: frozenset({JobStatus.QUEUED, JobStatus.CANCELLED}),
        JobStatus.COMPLETED: frozenset(),
        JobStatus.FAILED: frozenset(),
        JobStatus.CANCELLED: frozenset(),
    }
)


def allowed_targets(status: JobStatus) -> frozenset[JobStatus]:
    return ALLOWED_TRANSITIONS[status]


def can_transition(source: JobStatus, target: JobStatus) -> bool:
    return target in ALLOWED_TRANSITIONS[source]


def require_transition(job_id: object, source: JobStatus, target: JobStatus) -> None:
    if not can_transition(source, target):
        raise InvalidJobTransitionError(job_id, source.value, target.value)


def apply_transition(job: Job, target: JobStatus, *, at: datetime) -> None:
    """Validate and apply a lifecycle transition to a job entity.

    Callers that persist the change must hold the job row lock so that the
    observed source state cannot be modified concurrently.
    """

    require_transition(job.id, job.status, target)
    job.status = target
    job.updated_at = at

    if target is JobStatus.RUNNING:
        if job.started_at is None:
            job.started_at = at
    elif target in {JobStatus.COMPLETED, JobStatus.FAILED}:
        job.completed_at = at
        if job.started_at is not None:
            job.duration_ms = max(0, int((at - job.started_at).total_seconds() * 1000))
    elif target is JobStatus.CANCELLED:
        job.cancelled_at = at
