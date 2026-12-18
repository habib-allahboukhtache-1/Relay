import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.observability import (
    AlertInstance,
    AlertNotification,
    AlertState,
    ApiRequestRollup,
    JobLogEntry,
    TraceSpan,
)
from relay.models.queue import Queue
from relay.models.worker import Worker
from relay.observability.metrics import refresh_runtime_gauges, render_metrics
from relay.observability.rollups import (
    buffer_api_request,
    flush_api_rollups,
    snapshot_and_clear,
)
from relay.schemas.alerts import AlertOperator, AlertRuleCreate
from relay.schemas.assignments import AssignmentComplete
from relay.schemas.jobs import JobCreate
from relay.schemas.logs import TaskLogEntry
from relay.schemas.queues import QueueCreate
from relay.schemas.workers import WorkerRegister
from relay.services.alerts import AlertService
from relay.services.analytics import AnalyticsService
from relay.services.assignments import AssignmentService
from relay.services.job_logs import JobLogService
from relay.services.jobs import JobService
from relay.services.queues import QueueService
from relay.services.retention import RetentionService
from relay.services.traces import TraceService, persist_span_batch
from relay.services.workers import WorkerService
from tests.integration.support import job_payload, queue_payload, requires_database

pytestmark = requires_database


async def make_queue(session: AsyncSession, name: str = "email") -> Queue:
    return await QueueService(session).create(QueueCreate(**queue_payload(name)))


async def make_worker(session: AsyncSession) -> Worker:
    worker, _ = await WorkerService(session).register(
        WorkerRegister(
            name=f"worker-{uuid.uuid4().hex[:8]}",
            hostname="host",
            version="0.1.0",
            supported_queues=["email"],
            max_concurrency=4,
        )
    )
    return worker


async def test_runtime_gauges_reflect_database(session: AsyncSession) -> None:
    queue = await make_queue(session)
    await make_worker(session)
    await JobService(session).submit(JobCreate(**job_payload(str(queue.id))))

    await refresh_runtime_gauges(session)
    payload, _ = render_metrics()

    assert b'relay_queue_depth{queue="email",status="QUEUED"} 1.0' in payload
    assert b'relay_workers{status="ONLINE"} 1.0' in payload


async def test_analytics_overview_series_and_health(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    await JobService(session).submit(JobCreate(**job_payload(str(queue.id))))
    claimed = await AssignmentService(session).claim(worker.id)
    assert claimed is not None
    await AssignmentService(session).complete(
        worker.id,
        claimed.assignment.id,
        AssignmentComplete(fencing_token=claimed.assignment.fencing_token, result={"ok": True}),
    )

    overview = await AnalyticsService(session).overview(window_seconds=3600)
    series = await AnalyticsService(session).series(
        metric="jobs_submitted", window_seconds=3600, bucket_seconds=60
    )
    queues = await AnalyticsService(session).queue_health(window_seconds=3600)
    workers = await AnalyticsService(session).worker_health(window_seconds=3600)
    health = await AnalyticsService(session).health()

    assert overview.jobs_submitted >= 1
    assert overview.jobs_completed >= 1
    assert series.points
    email = next(item for item in queues if item.name == "email")
    assert email.completed >= 1
    assert email.throughput >= 1
    assert next(item for item in workers if item.id == worker.id).completed >= 1
    assert any(component.name == "database" for component in health.components)


async def test_api_rollups_feed_performance(session: AsyncSession) -> None:
    snapshot_and_clear()
    buffer_api_request("GET", "/api/v1/jobs", 200, 0.01)
    buffer_api_request("GET", "/api/v1/jobs", 500, 0.03)
    stored = await flush_api_rollups(session)

    performance = await AnalyticsService(session).api_performance(window_seconds=3600)

    assert stored >= 1
    assert performance.requests == 2
    assert performance.errors == 1
    assert performance.error_rate == 50


async def test_alert_lifecycle_and_notification_outbox(session: AsyncSession) -> None:
    service = AlertService(session)
    rule = await service.create_rule(
        AlertRuleCreate(
            name=f"offline-{uuid.uuid4().hex[:6]}",
            metric="offline_workers",
            operator=AlertOperator.GT,
            threshold=-1,
            window_seconds=0,
            notification_url="https://example.com/alerts",
        )
    )

    await service.evaluate()
    await service.evaluate()

    instance = await session.scalar(select(AlertInstance).where(AlertInstance.rule_id == rule.id))
    notification = await session.scalar(select(AlertNotification))
    assert instance is not None and instance.state is AlertState.FIRING
    assert notification is not None and notification.status.value == "PENDING"

    rule.threshold = 1_000_000
    await session.commit()
    await service.evaluate()
    await session.refresh(instance)
    assert instance.state is AlertState.RESOLVED


async def test_job_logs_are_persisted_and_searchable(session: AsyncSession) -> None:
    queue = await make_queue(session)
    worker = await make_worker(session)
    job = await JobService(session).submit(JobCreate(**job_payload(str(queue.id))))
    claimed = await AssignmentService(session).claim(worker.id)
    assert claimed is not None
    logs = JobLogService(session)
    logs.record_system(
        job_id=job.id,
        assignment_id=claimed.assignment.id,
        worker_id=worker.id,
        level="INFO",
        message="Job claimed",
    )
    await session.commit()
    await logs.record_task_logs(
        job_id=job.id,
        assignment_id=claimed.assignment.id,
        worker_id=worker.id,
        entries=[TaskLogEntry(level="WARNING", message="upstream slow", context={"provider": "x"})],
    )

    items, total = await logs.search(job_id=job.id)

    assert total == 3
    assert {item.source for item in items} == {"SYSTEM", "TASK"}
    by_level, level_total = await logs.search(job_id=job.id, level="WARNING")
    assert level_total == 1
    assert by_level[0].message == "upstream slow"
    _searched, searched_total = await logs.search(search="upstream")
    assert searched_total == 1


async def test_trace_storage_and_query(session: AsyncSession) -> None:
    trace_id = uuid.uuid4().hex
    parent = uuid.uuid4().hex[:16]
    child = uuid.uuid4().hex[:16]
    now = datetime.now(UTC)
    await persist_span_batch(
        session,
        [
            {
                "trace_id": trace_id,
                "span_id": parent,
                "parent_span_id": None,
                "name": "parent",
                "service": "relay-api",
                "component": "api",
                "kind": "SERVER",
                "status": "OK",
                "start_time": now,
                "end_time": now + timedelta(milliseconds=20),
                "duration_ms": 20,
                "attributes": {},
            },
            {
                "trace_id": trace_id,
                "span_id": child,
                "parent_span_id": parent,
                "name": "child",
                "service": "relay-api",
                "component": "api",
                "kind": "INTERNAL",
                "status": "ERROR",
                "start_time": now,
                "end_time": now + timedelta(milliseconds=10),
                "duration_ms": 10,
                "attributes": {"safe": "value"},
            },
        ],
    )

    traces, total = await TraceService(session).list_traces()
    spans = await TraceService(session).get_trace(trace_id)

    assert total >= 1
    assert next(item for item in traces if item["trace_id"] == trace_id)["error_count"] == 1
    assert len(spans) == 2
    by_name = {span.name: span for span in spans}
    assert by_name["child"].parent_span_id == by_name["parent"].span_id


async def test_retention_removes_old_telemetry(session: AsyncSession) -> None:
    old = datetime.now(UTC) - timedelta(days=3650)
    log = JobLogEntry(
        job_id=(
            await JobService(session).submit(
                JobCreate(**job_payload(str((await make_queue(session)).id)))
            )
        ).id,
        source="SYSTEM",
        level="INFO",
        message="old",
        context={},
        created_at=old,
    )
    span = TraceSpan(
        trace_id=uuid.uuid4().hex,
        span_id=uuid.uuid4().hex[:16],
        name="old",
        service="relay-api",
        kind="INTERNAL",
        status="OK",
        start_time=old,
        end_time=old,
        duration_ms=0,
        attributes={},
    )
    rollup = ApiRequestRollup(
        bucket_start=old,
        method="GET",
        path_group="/old",
        status_class="2xx",
        request_count=1,
        duration_sum_ms=1,
        error_count=0,
    )
    session.add_all([log, span, rollup])
    await session.commit()

    await RetentionService(session).cleanup()

    assert await session.get(JobLogEntry, log.id) is None
    assert await session.get(TraceSpan, span.id) is None
    assert await session.get(ApiRequestRollup, rollup.id) is None


async def test_observability_api_uses_real_data(api_client: AsyncClient) -> None:
    overview = await api_client.get("/api/v1/observability/overview")
    health = await api_client.get("/api/v1/observability/health")
    traces = await api_client.get("/api/v1/traces")

    assert overview.status_code == 200
    assert "jobs_submitted" in overview.json()
    assert health.status_code == 200
    assert any(item["name"] == "database" for item in health.json()["components"])
    assert traces.status_code == 200
