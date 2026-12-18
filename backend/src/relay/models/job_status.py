from enum import StrEnum


class JobStatus(StrEnum):
    """Lifecycle states for a logical job.

    Phase 2 defines the durable states. Distributed claiming and retry states
    are added in later phases without changing the meaning of terminal states.
    """

    PENDING = "PENDING"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    RETRY_WAIT = "RETRY_WAIT"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"

    @property
    def is_terminal(self) -> bool:
        return self in {JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED}
