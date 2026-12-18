import uuid
from datetime import UTC, datetime, timedelta

import pytest

from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.services.errors import InvalidJobTransitionError
from relay.services.state import ALLOWED_TRANSITIONS, apply_transition, can_transition

EXPECTED = {
    JobStatus.PENDING: {
        JobStatus.QUEUED,
        JobStatus.FAILED,
        JobStatus.CANCELLED,
    },
    JobStatus.QUEUED: {
        JobStatus.RUNNING,
        JobStatus.PENDING,
        JobStatus.CANCELLED,
    },
    JobStatus.RUNNING: {
        JobStatus.COMPLETED,
        JobStatus.FAILED,
        JobStatus.RETRY_WAIT,
        JobStatus.CANCELLED,
    },
    JobStatus.RETRY_WAIT: {JobStatus.QUEUED, JobStatus.CANCELLED},
    JobStatus.COMPLETED: set(),
    JobStatus.FAILED: set(),
    JobStatus.CANCELLED: set(),
}


def make_job(status: JobStatus = JobStatus.QUEUED) -> Job:
    return Job(
        id=uuid.uuid4(),
        name="Send receipt",
        task_type="email.send",
        queue_id=uuid.uuid4(),
        payload={"to": "person@example.com"},
        priority=10,
        status=status,
    )


@pytest.mark.parametrize("source", list(JobStatus))
@pytest.mark.parametrize("target", list(JobStatus))
def test_transition_matrix_is_exhaustive(source: JobStatus, target: JobStatus) -> None:
    assert can_transition(source, target) is (target in EXPECTED[source])
    assert ALLOWED_TRANSITIONS[source] == frozenset(EXPECTED[source])


def test_running_records_start_time() -> None:
    job = make_job(JobStatus.QUEUED)
    at = datetime(2026, 1, 1, tzinfo=UTC)

    apply_transition(job, JobStatus.RUNNING, at=at)

    assert job.status is JobStatus.RUNNING
    assert job.started_at == at
    assert job.updated_at == at


def test_completion_records_terminal_time_and_duration() -> None:
    started = datetime(2026, 1, 1, tzinfo=UTC)
    job = make_job(JobStatus.RUNNING)
    job.started_at = started

    apply_transition(job, JobStatus.COMPLETED, at=started + timedelta(seconds=2.5))

    assert job.completed_at == started + timedelta(seconds=2.5)
    assert job.duration_ms == 2500


def test_cancellation_records_cancel_time() -> None:
    at = datetime(2026, 1, 1, tzinfo=UTC)
    job = make_job(JobStatus.QUEUED)

    apply_transition(job, JobStatus.CANCELLED, at=at)

    assert job.cancelled_at == at
    assert job.completed_at is None


def test_invalid_transition_is_rejected() -> None:
    job = make_job(JobStatus.QUEUED)

    with pytest.raises(InvalidJobTransitionError) as caught:
        apply_transition(job, JobStatus.COMPLETED, at=datetime(2026, 1, 1, tzinfo=UTC))

    assert job.status is JobStatus.QUEUED
    assert caught.value.code == "invalid_job_transition"


def test_terminal_jobs_have_no_outgoing_transitions() -> None:
    for status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
        assert ALLOWED_TRANSITIONS[status] == frozenset()
