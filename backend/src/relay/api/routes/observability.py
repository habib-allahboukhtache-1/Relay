import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query

from relay.api.api_auth import ApiGuard
from relay.api.deps import SessionDep
from relay.schemas.analytics import (
    ApiPerformanceRead,
    MetricCatalogItem,
    MetricSeries,
    ObservabilityOverview,
    QueueHealthRead,
    SystemHealthRead,
    TraceDetail,
    TraceListPage,
    TraceSpanRead,
    TraceSummary,
    WorkerHealthRead,
    WorkflowHealthRead,
)
from relay.services.analytics import METRIC_CATALOG, AnalyticsService
from relay.services.errors import NotFoundError
from relay.services.traces import TraceService

router = APIRouter(prefix="/api/v1", tags=["observability"])

WindowParam = Annotated[int, Query(ge=60, le=2_592_000)]


@router.get("/observability/overview", response_model=ObservabilityOverview)
async def overview(
    session: SessionDep, principal: ApiGuard, window_seconds: WindowParam = 3600
) -> ObservabilityOverview:
    return await AnalyticsService(session).overview(
        window_seconds=window_seconds, owner_id=principal.owner_id
    )


@router.get("/observability/metrics", response_model=list[MetricCatalogItem])
async def metric_catalog() -> list[MetricCatalogItem]:
    return METRIC_CATALOG


@router.get("/observability/series", response_model=MetricSeries)
async def metric_series(
    session: SessionDep,
    principal: ApiGuard,
    metric: Annotated[str, Query(max_length=50)],
    window_seconds: WindowParam = 3600,
    bucket_seconds: Annotated[int, Query(ge=10, le=86_400)] = 60,
    queue_id: Annotated[uuid.UUID | None, Query()] = None,
    task_type: Annotated[str | None, Query(max_length=128)] = None,
) -> MetricSeries:
    return await AnalyticsService(session).series(
        metric=metric,
        window_seconds=window_seconds,
        bucket_seconds=bucket_seconds,
        queue_id=queue_id,
        task_type=task_type,
        owner_id=principal.owner_id,
    )


@router.get("/observability/queues", response_model=list[QueueHealthRead])
async def queue_health(
    session: SessionDep, principal: ApiGuard, window_seconds: WindowParam = 3600
) -> list[QueueHealthRead]:
    return await AnalyticsService(session).queue_health(
        window_seconds=window_seconds, owner_id=principal.owner_id
    )


@router.get("/observability/workers", response_model=list[WorkerHealthRead])
async def worker_health(
    session: SessionDep, principal: ApiGuard, window_seconds: WindowParam = 3600
) -> list[WorkerHealthRead]:
    return await AnalyticsService(session).worker_health(
        window_seconds=window_seconds, owner_id=principal.owner_id
    )


@router.get("/observability/workflows", response_model=WorkflowHealthRead)
async def workflow_health(
    session: SessionDep, principal: ApiGuard, window_seconds: WindowParam = 3600
) -> WorkflowHealthRead:
    return await AnalyticsService(session).workflow_health(
        window_seconds=window_seconds, owner_id=principal.owner_id
    )


@router.get("/observability/api", response_model=ApiPerformanceRead)
async def api_performance(
    session: SessionDep, window_seconds: WindowParam = 3600
) -> ApiPerformanceRead:
    return await AnalyticsService(session).api_performance(window_seconds=window_seconds)


@router.get("/observability/health", response_model=SystemHealthRead)
async def system_health(session: SessionDep) -> SystemHealthRead:
    return await AnalyticsService(session).health()


@router.get("/traces", response_model=TraceListPage)
async def list_traces(
    session: SessionDep,
    principal: ApiGuard,
    service: Annotated[str | None, Query(max_length=50)] = None,
    status: Annotated[str | None, Query(pattern=r"^(UNSET|OK|ERROR)$")] = None,
    start: Annotated[datetime | None, Query()] = None,
    end: Annotated[datetime | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TraceListPage:
    items, total = await TraceService(session).list_traces(
        service=service,
        status=status,
        start=start,
        end=end,
        limit=limit,
        offset=offset,
        owner_id=principal.owner_id,
    )
    return TraceListPage(
        items=[TraceSummary.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/traces/{trace_id}", response_model=TraceDetail)
async def get_trace(
    trace_id: str, session: SessionDep, principal: ApiGuard
) -> TraceDetail:
    spans = await TraceService(session).get_trace(trace_id, owner_id=principal.owner_id)
    if not spans:
        raise NotFoundError(f"Trace {trace_id} was not found.")
    return TraceDetail(
        trace_id=trace_id,
        spans=[TraceSpanRead.model_validate(span) for span in spans],
    )