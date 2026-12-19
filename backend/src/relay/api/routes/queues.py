import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from relay.api.deps import SessionDep
from relay.models.job_status import JobStatus
from relay.schemas.jobs import JobOrder, JobPage, JobRead
from relay.schemas.queues import QueueCreate, QueuePage, QueueRead, QueueStats, QueueUpdate
from relay.services.queues import QueueService

router = APIRouter(prefix="/api/v1/queues", tags=["queues"])

LimitParam = Annotated[int, Query(ge=1, le=100)]
OffsetParam = Annotated[int, Query(ge=0)]


@router.post("", response_model=QueueRead, status_code=status.HTTP_201_CREATED)
async def create_queue(body: QueueCreate, session: SessionDep) -> QueueRead:
    queue = await QueueService(session).create(body)
    return QueueRead.model_validate(queue)


@router.get("", response_model=QueuePage)
async def list_queues(
    session: SessionDep,
    q: Annotated[str | None, Query(max_length=100)] = None,
    is_active: Annotated[bool | None, Query()] = None,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> QueuePage:
    items, total = await QueueService(session).list_queues(
        search=q, is_active=is_active, limit=limit, offset=offset
    )
    return QueuePage(
        items=[QueueRead.model_validate(queue) for queue in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/statistics", response_model=list[QueueStats])
async def all_queue_stats(session: SessionDep) -> list[QueueStats]:
    return await QueueService(session).all_stats()


@router.get("/{queue_id}", response_model=QueueRead)
async def get_queue(queue_id: uuid.UUID, session: SessionDep) -> QueueRead:
    queue = await QueueService(session).get(queue_id)
    return QueueRead.model_validate(queue)


@router.patch("/{queue_id}", response_model=QueueRead)
async def update_queue(queue_id: uuid.UUID, body: QueueUpdate, session: SessionDep) -> QueueRead:
    queue = await QueueService(session).update(queue_id, body)
    return QueueRead.model_validate(queue)


@router.post("/{queue_id}/activate", response_model=QueueRead)
async def activate_queue(queue_id: uuid.UUID, session: SessionDep) -> QueueRead:
    queue = await QueueService(session).set_active(queue_id, active=True)
    return QueueRead.model_validate(queue)


@router.post("/{queue_id}/deactivate", response_model=QueueRead)
async def deactivate_queue(queue_id: uuid.UUID, session: SessionDep) -> QueueRead:
    queue = await QueueService(session).set_active(queue_id, active=False)
    return QueueRead.model_validate(queue)


@router.get("/{queue_id}/stats", response_model=QueueStats)
async def queue_stats(queue_id: uuid.UUID, session: SessionDep) -> QueueStats:
    return await QueueService(session).stats(queue_id)


@router.get("/{queue_id}/jobs", response_model=JobPage)
async def list_queue_jobs(
    queue_id: uuid.UUID,
    session: SessionDep,
    status_filter: Annotated[JobStatus | None, Query(alias="status")] = None,
    priority: Annotated[int | None, Query(ge=0, le=100)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    order_by: Annotated[JobOrder, Query()] = JobOrder.PRIORITY,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> JobPage:
    items, total = await QueueService(session).list_jobs(
        queue_id,
        status=status_filter,
        priority=priority,
        search=q,
        order=order_by,
        limit=limit,
        offset=offset,
    )
    return JobPage(
        items=[JobRead.model_validate(job) for job in items],
        total=total,
        limit=limit,
        offset=offset,
    )
