from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from relay.api.deps import SessionDep
from relay.models.worker import Worker
from relay.services.errors import WorkerAuthenticationError
from relay.services.workers import WorkerService

bearer_scheme = HTTPBearer(auto_error=False)


async def get_worker(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: SessionDep,
) -> Worker:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise WorkerAuthenticationError("Send the worker token as a Bearer credential.")
    return await WorkerService(session).authenticate(credentials.credentials)


WorkerDep = Annotated[Worker, Depends(get_worker)]
