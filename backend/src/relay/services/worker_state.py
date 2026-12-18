from collections.abc import Mapping
from datetime import datetime
from types import MappingProxyType

from relay.models.worker import Worker
from relay.models.worker_status import WorkerStatus
from relay.services.errors import InvalidWorkerTransitionError

ALLOWED_WORKER_TRANSITIONS: Mapping[WorkerStatus, frozenset[WorkerStatus]] = MappingProxyType(
    {
        WorkerStatus.STARTING: frozenset({WorkerStatus.ONLINE, WorkerStatus.OFFLINE}),
        WorkerStatus.ONLINE: frozenset(
            {
                WorkerStatus.BUSY,
                WorkerStatus.DRAINING,
                WorkerStatus.UNHEALTHY,
                WorkerStatus.OFFLINE,
            }
        ),
        WorkerStatus.BUSY: frozenset(
            {
                WorkerStatus.ONLINE,
                WorkerStatus.DRAINING,
                WorkerStatus.UNHEALTHY,
                WorkerStatus.OFFLINE,
            }
        ),
        WorkerStatus.DRAINING: frozenset(
            {
                WorkerStatus.OFFLINE,
                WorkerStatus.UNHEALTHY,
                WorkerStatus.ONLINE,
                WorkerStatus.BUSY,
            }
        ),
        WorkerStatus.UNHEALTHY: frozenset(
            {WorkerStatus.ONLINE, WorkerStatus.BUSY, WorkerStatus.OFFLINE}
        ),
        WorkerStatus.OFFLINE: frozenset({WorkerStatus.ONLINE}),
    }
)


def allowed_worker_targets(status: WorkerStatus) -> frozenset[WorkerStatus]:
    return ALLOWED_WORKER_TRANSITIONS[status]


def can_worker_transition(source: WorkerStatus, target: WorkerStatus) -> bool:
    return target in ALLOWED_WORKER_TRANSITIONS[source]


def require_worker_transition(
    worker_id: object, source: WorkerStatus, target: WorkerStatus
) -> None:
    if not can_worker_transition(source, target):
        raise InvalidWorkerTransitionError(worker_id, source.value, target.value)


def apply_worker_status(worker: Worker, target: WorkerStatus, *, at: datetime) -> None:
    require_worker_transition(worker.id, worker.status, target)
    worker.status = target
    worker.updated_at = at
