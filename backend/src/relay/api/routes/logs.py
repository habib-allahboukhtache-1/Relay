import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query

from relay.api.api_auth import ApiGuard
from relay.api.deps import SessionDep
from relay.schemas.logs import JobLogPage, JobLogRead
from relay.services.job_logs import JobLogService
from relay.services.jobs import JobService

router = APIRouter(prefix="/api/v1", tags=["observability"])

LimitParam = Annotated[int, Query(ge=1, le=200)]
OffsetParam = Annotated[int, Query(ge=0)]


@router.get("/logs", response_model=JobLogPage)
async def search_logs(
    session: SessionDep,
    principal: ApiGuard,
    job_id: Annotated[uuid.UUID | None, Query()] = None,
    worker_id: Annotated[uuid.UUID | None, Query()] = None,
    workflow_execution_id: Annotated[uuid.UUID | None, Query()] = None,
    trace_id: Annotated[str | None, Query(pattern=r"^[0-9a-f]{32}$")] = None,
    level: Annotated[str | None, Query(pattern=r"^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$")] = None,
    source: Annotated[str | None, Query(pattern=r"^(SYSTEM|TASK)$")] = None,
    start: Annotated[datetime | None, Query()] = None,
    end: Annotated[datetime | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: LimitParam = 50,
    offset: OffsetParam = 0,
) -> JobLogPage:
    items, total = await JobLogService(session).search(
        job_id=job_id,
        worker_id=worker_id,
        workflow_execution_id=workflow_execution_id,
        trace_id=trace_id,
        level=level,
        source=source,
        start=start,
        end=end,
        search=q,
        limit=limit,
        offset=offset,
        owner_id=principal.owner_id,
    )
    return JobLogPage(
        items=[JobLogRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/jobs/{job_id}/logs", response_model=JobLogPage)
async def job_logs(
    job_id: uuid.UUID,
    session: SessionDep,
    principal: ApiGuard,
    limit: LimitParam = 50,
    offset: OffsetParam = 0,
) -> JobLogPage:
    await JobService(session).get(job_id, owner_id=principal.owner_id)
    items, total = await JobLogService(session).search(
        job_id=job_id, limit=limit, offset=offset, owner_id=principal.owner_id
    )
    return JobLogPage(
        items=[JobLogRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )