from fastapi import APIRouter, status

from relay.api.deps import SessionDep
from relay.api.worker_auth import RegisterPrincipal, WorkerDep
from relay.core.config import settings
from relay.schemas.workers import (
    WorkerHeartbeat,
    WorkerHeartbeatResponse,
    WorkerRead,
    WorkerRegister,
    WorkerRegistration,
)
from relay.services.workers import WorkerService

router = APIRouter(prefix="/internal/v1/workers", tags=["internal-workers"])


@router.post(
    "/register",
    response_model=WorkerRegistration,
    status_code=status.HTTP_201_CREATED,
)
async def register_worker(
    body: WorkerRegister, session: SessionDep, principal: RegisterPrincipal
) -> WorkerRegistration:
    worker, token = await WorkerService(session).register(body, owner_id=principal.owner_id)
    return WorkerRegistration(
        worker_id=worker.id,
        name=worker.name,
        token=token,
        status=worker.status,
        heartbeat_interval_seconds=settings.worker_heartbeat_interval_seconds,
        lease_seconds=settings.assignment_lease_seconds,
        max_concurrency=worker.max_concurrency,
        supported_queues=body.supported_queues,
    )


@router.get("/me", response_model=WorkerRead)
async def get_current_worker(worker: WorkerDep, session: SessionDep) -> WorkerRead:
    loaded = await WorkerService(session).get(worker.id)
    return WorkerRead.model_validate(loaded)


@router.post("/heartbeat", response_model=WorkerHeartbeatResponse)
async def heartbeat(
    body: WorkerHeartbeat, worker: WorkerDep, session: SessionDep
) -> WorkerHeartbeatResponse:
    updated, server_time, lease_expires_at, cancelled_assignment_ids = await WorkerService(
        session
    ).heartbeat(worker.id, body)
    return WorkerHeartbeatResponse(
        worker_id=updated.id,
        status=updated.status,
        active_jobs=updated.active_jobs,
        available_capacity=updated.available_capacity,
        drain_requested=updated.draining_requested,
        cancelled_assignment_ids=cancelled_assignment_ids,
        lease_seconds=settings.assignment_lease_seconds,
        lease_expires_at=lease_expires_at,
        server_time=server_time,
    )


@router.post("/drain", response_model=WorkerRead)
async def drain_current_worker(worker: WorkerDep, session: SessionDep) -> WorkerRead:
    service = WorkerService(session)
    drained = await service.request_drain(worker.id)
    return WorkerRead.model_validate(await service.get(drained.id))


@router.post("/deregister", response_model=WorkerRead)
async def deregister_worker(worker: WorkerDep, session: SessionDep) -> WorkerRead:
    service = WorkerService(session)
    removed = await service.deregister(worker.id)
    return WorkerRead.model_validate(await service.get(removed.id))
