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


class UnauthorizedError(DomainError):
    status_code = 401
    code = "unauthorized"


class WorkerAuthenticationError(UnauthorizedError):
    code = "invalid_worker_token"


class WorkerOfflineError(UnauthorizedError):
    code = "worker_offline"

    def __init__(self) -> None:
        super().__init__("This worker is offline. Register again to receive a new token.")


class WorkerNameConflictError(ConflictError):
    code = "worker_name_conflict"


class WorkerNotEligibleError(ConflictError):
    code = "worker_not_eligible"


class WorkerAtCapacityError(ConflictError):
    code = "worker_at_capacity"


class WorkerHasActiveJobsError(ConflictError):
    code = "worker_has_active_jobs"


class InvalidWorkerTransitionError(ConflictError):
    code = "invalid_worker_transition"

    def __init__(self, worker_id: object, source: str, target: str) -> None:
        super().__init__(f"Worker {worker_id} cannot transition from {source} to {target}.")
        self.worker_id = worker_id
        self.source = source
        self.target = target


class AssignmentNotFoundError(NotFoundError):
    code = "assignment_not_found"


class AssignmentOwnershipError(DomainError):
    status_code = 403
    code = "assignment_owned_by_other_worker"

    def __init__(self, assignment_id: object) -> None:
        super().__init__(f"Assignment {assignment_id} belongs to a different worker.")
        self.assignment_id = assignment_id


class AssignmentNotActiveError(ConflictError):
    code = "assignment_not_active"

    def __init__(self, assignment_id: object, status: str) -> None:
        super().__init__(f"Assignment {assignment_id} is {status}, not ACTIVE.")
        self.assignment_id = assignment_id
        self.assignment_status = status


class InvalidFencingTokenError(ConflictError):
    code = "invalid_fencing_token"

    def __init__(self, assignment_id: object) -> None:
        super().__init__(f"The fencing token for assignment {assignment_id} is not current.")
        self.assignment_id = assignment_id


class IdempotencyKeyConflictError(ConflictError):
    code = "idempotency_key_conflict"

    def __init__(self, key: str) -> None:
        super().__init__(
            f"Idempotency key '{key}' was already used with a different request payload."
        )
        self.key = key


class DeadLetterNotFoundError(NotFoundError):
    code = "dead_letter_not_found"


class DeadLetterStateConflictError(ConflictError):
    code = "dead_letter_state_conflict"


class InvalidScheduleError(DomainError):
    status_code = 422
    code = "invalid_schedule"


class JobNotEligibleForDependenciesError(ConflictError):
    code = "job_not_eligible_for_dependencies"


class DependencyCycleError(DomainError):
    status_code = 422
    code = "dependency_cycle"


class ScheduleNameConflictError(ConflictError):
    code = "schedule_name_conflict"


class ApiKeyAuthenticationError(UnauthorizedError):
    code = "invalid_api_key"


class ApiKeyExpiredError(UnauthorizedError):
    code = "api_key_expired"

    def __init__(self, message: str = "The API key has expired.") -> None:
        super().__init__(message)


class ApiKeyRevokedError(UnauthorizedError):
    code = "api_key_revoked"

    def __init__(self, message: str = "The API key has been revoked.") -> None:
        super().__init__(message)


class InsufficientScopeError(DomainError):
    status_code = 403
    code = "insufficient_scope"

    def __init__(self, required_scope: str) -> None:
        super().__init__(f"This credential lacks the '{required_scope}' scope.")
        self.required_scope = required_scope


class RateLimitExceededError(DomainError):
    status_code = 429
    code = "rate_limited"

    def __init__(self, retry_after: int) -> None:
        super().__init__("API rate limit exceeded.")
        self.retry_after = retry_after


class WebhookNotFoundError(NotFoundError):
    code = "webhook_not_found"


class WebhookDeliveryNotFoundError(NotFoundError):
    code = "webhook_delivery_not_found"


class InvalidWebhookDestinationError(DomainError):
    status_code = 422
    code = "invalid_webhook_destination"


class UserAuthenticationError(UnauthorizedError):
    code = "invalid_credentials"

    def __init__(self) -> None:
        super().__init__("Email or password is incorrect.")


class UserInactiveError(UnauthorizedError):
    code = "user_inactive"


class SignupClosedError(DomainError):
    status_code = 403
    code = "signup_closed"


class SignupCodeInvalidError(DomainError):
    status_code = 403
    code = "signup_code_invalid"


class EmailAlreadyExistsError(ConflictError):
    code = "email_already_exists"
