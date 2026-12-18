from typing import Any


class RelayError(Exception):
    """Base error for the Relay SDK."""


class RelayNetworkError(RelayError):
    def __init__(self, message: str, *, cause: Exception | None = None) -> None:
        super().__init__(message)
        self.cause = cause


class RelayTimeoutError(RelayNetworkError):
    pass


class RelayAPIError(RelayError):
    def __init__(
        self,
        status_code: int,
        code: str,
        detail: str,
        *,
        request_id: str | None = None,
        errors: list[dict[str, Any]] | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(f"{status_code} {code}: {detail}")
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.request_id = request_id
        self.errors = errors or []
        self.retry_after = retry_after


class RelayAuthenticationError(RelayAPIError):
    pass


class RelayAuthorizationError(RelayAPIError):
    pass


class RelayValidationError(RelayAPIError):
    pass


class RelayNotFoundError(RelayAPIError):
    pass


class RelayConflictError(RelayAPIError):
    pass


class RelayRateLimitError(RelayAPIError):
    pass


class RelayServerError(RelayAPIError):
    pass
