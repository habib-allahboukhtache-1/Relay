from enum import StrEnum


class WorkerStatus(StrEnum):
    STARTING = "STARTING"
    ONLINE = "ONLINE"
    BUSY = "BUSY"
    DRAINING = "DRAINING"
    OFFLINE = "OFFLINE"
    UNHEALTHY = "UNHEALTHY"

    @property
    def is_available(self) -> bool:
        return self in {WorkerStatus.ONLINE, WorkerStatus.BUSY}

    @property
    def is_terminal(self) -> bool:
        return self is WorkerStatus.OFFLINE
