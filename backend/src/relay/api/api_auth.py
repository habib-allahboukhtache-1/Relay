import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request, Response
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from relay.api.deps import SessionDep
from relay.core.config import settings
from relay.domain.scopes import ALLOWED_SCOPES, Scope
from relay.infrastructure.redis import redis_client
from relay.services.api_keys import ApiKeyService
from relay.services.errors import (
    ApiKeyAuthenticationError,
    InsufficientScopeError,
    RateLimitExceededError,
)
from relay.services.rate_limit import RateLimiter

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class ApiPrincipal:
    id: str
    name: str
    scopes: frozenset[str]
    key_prefix: str | None = None
    api_key_id: uuid.UUID | None = None

    @property
    def is_development(self) -> bool:
        return self.api_key_id is None


async def get_api_principal(
    request: Request,
    session: SessionDep,
    header_key: Annotated[str | None, Depends(api_key_header)] = None,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> ApiPrincipal:
    bearer = credentials.credentials if credentials is not None else None
    secret = header_key or bearer

    if secret is not None:
        if bearer is not None and header_key is None and not bearer.startswith("rk_"):
            raise ApiKeyAuthenticationError(
                "Worker credentials are not accepted by the public API."
            )
        key = await ApiKeyService(session).authenticate(secret)
        return ApiPrincipal(
            id=str(key.id),
            name=key.name,
            scopes=frozenset(key.scopes),
            key_prefix=key.key_prefix,
            api_key_id=key.id,
        )

    if settings.require_api_auth:
        raise ApiKeyAuthenticationError(
            "Provide an API key with X-API-Key or Authorization: Bearer rk_..."
        )

    return ApiPrincipal(
        id="development",
        name="development",
        scopes=frozenset(ALLOWED_SCOPES),
    )


def required_scope(method: str, path: str) -> Scope:
    read = method in {"GET", "HEAD"}
    if path.startswith("/api/v1/api-keys"):
        return Scope.API_KEYS_MANAGE
    if path.startswith("/api/v1/webhooks"):
        return Scope.WEBHOOKS_MANAGE
    if path.startswith(("/api/v1/alert-rules", "/api/v1/alerts")):
        return Scope.OBSERVABILITY_READ if read else Scope.ALERTS_MANAGE
    if path.startswith(("/api/v1/logs", "/api/v1/traces", "/api/v1/observability")):
        return Scope.OBSERVABILITY_READ
    if path.startswith("/api/v1/queues"):
        return Scope.QUEUES_READ if read else Scope.QUEUES_WRITE
    if path.startswith("/api/v1/workers"):
        return Scope.WORKERS_READ if read else Scope.WORKERS_WRITE
    if path.startswith("/api/v1/schedules"):
        return Scope.SCHEDULES_READ if read else Scope.SCHEDULES_WRITE
    if path.startswith(("/api/v1/workflows", "/api/v1/workflow-executions")):
        return Scope.WORKFLOWS_READ if read else Scope.WORKFLOWS_WRITE
    return Scope.JOBS_READ if read else Scope.JOBS_WRITE


async def api_guard(
    request: Request,
    response: Response,
    principal: Annotated[ApiPrincipal, Depends(get_api_principal)],
) -> ApiPrincipal:
    if settings.rate_limit_enabled:
        identifier = principal.id
        if principal.is_development:
            identifier = request.client.host if request.client else "anonymous"
        result = await RateLimiter(
            redis_client, limit_per_minute=settings.api_rate_limit_per_minute
        ).check(identifier)
        response.headers["X-RateLimit-Limit"] = str(result.limit)
        response.headers["X-RateLimit-Remaining"] = str(result.remaining)
        response.headers["X-RateLimit-Reset"] = str(result.retry_after)
        if not result.allowed:
            raise RateLimitExceededError(result.retry_after)

    scope = required_scope(request.method, request.url.path)
    if scope.value not in principal.scopes:
        raise InsufficientScopeError(scope.value)
    return principal


ApiGuard = Annotated[ApiPrincipal, Depends(api_guard)]
