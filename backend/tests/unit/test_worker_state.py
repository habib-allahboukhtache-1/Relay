import uuid
from datetime import UTC, datetime

import pytest

from relay.models.worker import Worker
from relay.models.worker_status import WorkerStatus
from relay.services.errors import InvalidWorkerTransitionError
from relay.services.worker_state import (
    ALLOWED_WORKER_TRANSITIONS,
    apply_worker_status,
    can_worker_transition,
)

EXPECTED = {
    WorkerStatus.STARTING: {WorkerStatus.ONLINE, WorkerStatus.OFFLINE},
    WorkerStatus.ONLINE: {
        WorkerStatus.BUSY,
        WorkerStatus.DRAINING,
        WorkerStatus.UNHEALTHY,
        WorkerStatus.OFFLINE,
    },
    WorkerStatus.BUSY: {
        WorkerStatus.ONLINE,
        WorkerStatus.DRAINING,
        WorkerStatus.UNHEALTHY,
        WorkerStatus.OFFLINE,
    },
    WorkerStatus.DRAINING: {
        WorkerStatus.OFFLINE,
        WorkerStatus.UNHEALTHY,
        WorkerStatus.ONLINE,
        WorkerStatus.BUSY,
    },
    WorkerStatus.UNHEALTHY: {
        WorkerStatus.ONLINE,
        WorkerStatus.BUSY,
        WorkerStatus.OFFLINE,
    },
    WorkerStatus.OFFLINE: {WorkerStatus.ONLINE},
}


def make_worker(status: WorkerStatus) -> Worker:
    return Worker(
        id=uuid.uuid4(),
        name="worker-test",
        hostname="localhost",
        version="0.1.0",
        status=status,
        token_hash="0" * 64,
        max_concurrency=2,
    )


@pytest.mark.parametrize("source", list(WorkerStatus))
@pytest.mark.parametrize("target", list(WorkerStatus))
def test_worker_transition_matrix(source: WorkerStatus, target: WorkerStatus) -> None:
    assert can_worker_transition(source, target) is (target in EXPECTED[source])
    assert ALLOWED_WORKER_TRANSITIONS[source] == frozenset(EXPECTED[source])


def test_apply_worker_status_updates_state_and_timestamp() -> None:
    worker = make_worker(WorkerStatus.ONLINE)
    at = datetime(2026, 1, 1, tzinfo=UTC)

    apply_worker_status(worker, WorkerStatus.BUSY, at=at)

    assert worker.status is WorkerStatus.BUSY
    assert worker.updated_at == at


def test_invalid_worker_transition_is_rejected() -> None:
    worker = make_worker(WorkerStatus.OFFLINE)

    with pytest.raises(InvalidWorkerTransitionError):
        apply_worker_status(worker, WorkerStatus.DRAINING, at=datetime.now(UTC))

    assert worker.status is WorkerStatus.OFFLINE
