export class RelayError extends Error {
  constructor(message: string) {
    super(message)
    this.name = new.target.name
  }
}

export class RelayNetworkError extends RelayError {
  constructor(message: string, readonly cause?: unknown) {
    super(message)
  }
}

export class RelayTimeoutError extends RelayNetworkError {}

export class RelayAPIError extends RelayError {
  constructor(
    readonly statusCode: number,
    readonly code: string,
    readonly detail: string,
    readonly requestId?: string,
    readonly errors?: { message?: string }[],
  ) {
    super(`${statusCode} ${code}: ${detail}`)
  }
}

export class RelayAuthenticationError extends RelayAPIError {}
export class RelayAuthorizationError extends RelayAPIError {}
export class RelayValidationError extends RelayAPIError {}
export class RelayNotFoundError extends RelayAPIError {}
export class RelayConflictError extends RelayAPIError {}
export class RelayRateLimitError extends RelayAPIError {}
export class RelayServerError extends RelayAPIError {}
