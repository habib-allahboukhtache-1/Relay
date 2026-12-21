from typing import Annotated

from fastapi import Depends
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from relay.api.api_auth import ApiPrincipal
from relay.api.deps import SessionDep
from relay.core.config import settings
from relay.domain.scopes import ALLOWED_SCOPES
from relay.models.worker import Worker
from relay.services.api_keys import ApiKeyService
from relay.services.errors import ApiKeyAuthenticationError, WorkerAuthenticationError
from relay.services.workers import WorkerService

bearer_scheme = HTTPBearer(auto_error=False)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def get_worker(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: SessionDep,
) -> Worker:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise WorkerAuthenticationError("Send the worker token as a Bearer credential.")
    return await WorkerService(session).authenticate(credentials.credentials)


WorkerDep = Annotated[Worker, Depends(get_worker)]


async def get_register_principal(
    session: SessionDep,
    header_key: Annotated[str | None, Depends(api_key_header)] = None,
) -> ApiPrincipal:
    """Resolve the owner of a worker registration from its API key.

    Workers register with the API key of the account that owns them; the
    owner is bound to the worker and used to scope queue resolution. In
    development mode (auth disabled) an unauthenticated registration stays
    on the platform namespace.
    """
    if header_key is None:
        if settings.require_api_auth:
            raise ApiKeyAuthenticationError("Register workers with an API key (X-API-Key).")
        return ApiPrincipal(
            id="development",
            name="development",
            scopes=frozenset(ALLOWED_SCOPES),
        )
    key = await ApiKeyService(session).authenticate(header_key)
    return ApiPrincipal(
        id=str(key.id),
        name=key.name,
        scopes=frozenset(key.scopes),
        owner_id=key.owner_id,
        key_prefix=key.key_prefix,
        api_key_id=key.id,
    )


RegisterPrincipal = Annotated[ApiPrincipal, Depends(get_register_principal)]
