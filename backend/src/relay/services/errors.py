class DomainError(Exception):
    """Base class for errors that describe application rules, not transport."""

    status_code = 400
    code = "domain_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    status_code = 404
    code = "not_found"


class ConflictError(DomainError):
    status_code = 409
    code = "conflict"


class QueueNameConflictError(ConflictError):
    code = "queue_name_conflict"


class QueueInactiveError(ConflictError):
    code = "queue_inactive"


class InvalidJobTransitionError(ConflictError):
    code = "invalid_job_transition"

    def __init__(self, job_id: object, source: str, target: str) -> None:
        super().__init__(f"Job {job_id} cannot transition from {source} to {target}.")
        self.job_id = job_id
        self.source = source
        self.target = target


class RunningJobCancellationError(ConflictError):
    code = "running_job_not_cancellable"

    def __init__(self, job_id: object) -> None:
        super().__init__(
            f"Job {job_id} is running. Cancellation requires worker cooperation, "
            "which is introduced in Phase 3."
        )
        self.job_id = job_id
