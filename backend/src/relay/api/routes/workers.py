import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from relay.api.api_auth import ApiGuard
from relay.api.deps import SessionDep
from relay.models.assignment_status import AssignmentStatus
from relay.models.worker_status import WorkerStatus
from relay.schemas.assignments import AssignmentPage, AssignmentRead
from relay.schemas.workers import WorkerPage, WorkerRead
from relay.services.assignments import AssignmentService
from relay.services.workers import WorkerService

router = APIRouter(prefix="/api/v1/workers", tags=["workers"])

LimitParam = Annotated[int, Query(ge=1, le=100)]
OffsetParam = Annotated[int, Query(ge=0)]


@router.get("", response_model=WorkerPage)
async def list_workers(
    session: SessionDep,
    principal: ApiGuard,
    status_filter: Annotated[WorkerStatus | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> WorkerPage:
    workers, total = await WorkerService(session).list_workers(
        status=status_filter, search=q, limit=limit, offset=offset, owner_id=principal.owner_id
    )
    return WorkerPage(
        items=[WorkerRead.model_validate(worker) for worker in workers],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{worker_id}", response_model=WorkerRead)
async def get_worker(worker_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> WorkerRead:
    worker = await WorkerService(session).get(worker_id, owner_id=principal.owner_id)
    return WorkerRead.model_validate(worker)


@router.post("/{worker_id}/drain", response_model=WorkerRead)
async def drain_worker(worker_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> WorkerRead:
    service = WorkerService(session)
    await service.request_drain(worker_id, owner_id=principal.owner_id)
    return WorkerRead.model_validate(await service.get(worker_id, owner_id=principal.owner_id))


@router.post("/{worker_id}/resume", response_model=WorkerRead)
async def resume_worker(worker_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> WorkerRead:
    service = WorkerService(session)
    await service.resume(worker_id, owner_id=principal.owner_id)
    return WorkerRead.model_validate(await service.get(worker_id, owner_id=principal.owner_id))


@router.post("/{worker_id}/deregister", response_model=WorkerRead)
async def deregister_worker(
    worker_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> WorkerRead:
    service = WorkerService(session)
    await service.deregister(worker_id, owner_id=principal.owner_id)
    return WorkerRead.model_validate(await service.get(worker_id, owner_id=principal.owner_id))


@router.get("/{worker_id}/assignments", response_model=AssignmentPage)
async def list_worker_assignments(
    worker_id: uuid.UUID,
    session: SessionDep,
    principal: ApiGuard,
    status_filter: Annotated[AssignmentStatus | None, Query(alias="status")] = None,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> AssignmentPage:
    await WorkerService(session).get(worker_id, owner_id=principal.owner_id)
    assignments, total = await AssignmentService(session).list_for_worker(
        worker_id, status=status_filter, limit=limit, offset=offset
    )
    return AssignmentPage(
        items=[AssignmentRead.model_validate(assignment) for assignment in assignments],
        total=total,
        limit=limit,
        offset=offset,
    )
