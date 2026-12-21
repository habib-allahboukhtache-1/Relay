import asyncio
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from relay.core.config import settings
from relay.infrastructure.redis import redis_client
from relay.models.assignment import JobAssignment
from relay.models.assignment_status import AssignmentStatus
from relay.models.dead_letter import DeadLetterEntry
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.observability import (
    AlertInstance,
    AlertRule,
    AlertState,
    ApiRequestRollup,
)
from relay.models.queue import Queue
from relay.models.worker import Worker, worker_queue_subscriptions
from relay.models.worker_status import WorkerStatus
from relay.models.workflow import Workflow, WorkflowExecution, WorkflowExecutionStatus
from relay.schemas.analytics import (
    ApiPathPerformance,
    ApiPerformanceRead,
    ComponentHealthRead,
    MetricCatalogItem,
    MetricPoint,
    MetricSeries,
    ObservabilityOverview,
    QueueHealthRead,
    SystemHealthRead,
    WorkerHealthRead,
    WorkflowHealthRead,
)
from relay.services.clock import database_now
from relay.services.heartbeats import get_heartbeat

METRIC_CATALOG = [
    MetricCatalogItem(name="jobs_submitted", description="Jobs created", unit="jobs"),
    MetricCatalogItem(name="jobs_completed", description="Jobs completed", unit="jobs"),
    MetricCatalogItem(name="jobs_failed", description="Jobs permanently failed", unit="jobs"),
    MetricCatalogItem(name="retries", description="Retry attempts claimed", unit="attempts"),
    MetricCatalogItem(
        name="dead_letters", description="Dead-letter entries created", unit="entries"
    ),
    MetricCatalogItem(
        name="execution_duration_avg_ms", description="Average attempt duration", unit="ms"
    ),
    MetricCatalogItem(name="queue_wait_avg_ms", description="Average claim wait", unit="ms"),
    MetricCatalogItem(name="api_requests", description="HTTP API requests", unit="requests"),
    MetricCatalogItem(name="api_avg_latency_ms", description="Average API latency", unit="ms"),
    MetricCatalogItem(name="api_error_rate", description="API 4xx/5xx percentage", unit="percent"),
]


def _bucket(column: Any, seconds: int) -> Any:
    return func.to_timestamp(func.floor(func.extract("epoch", column) / seconds) * seconds)


class AnalyticsService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def overview(
        self, *, window_seconds: int = 3600, owner_id: uuid.UUID | None = None
    ) -> ObservabilityOverview:
        now = await database_now(self.session)
        start = now - timedelta(seconds=window_seconds)

        async def count(statement: Any) -> int:
            return int(await self.session.scalar(statement) or 0)

        def job_scope(statement: Any) -> Any:
            if owner_id is not None:
                statement = statement.where(Job.owner_id == owner_id)
            return statement

        submitted = await count(
            job_scope(select(func.count()).select_from(Job).where(Job.created_at >= start))
        )
        completed = await count(
            job_scope(
                select(func.count())
                .select_from(Job)
                .where(Job.status == JobStatus.COMPLETED, Job.completed_at >= start)
            )
        )
        failed = await count(
            job_scope(
                select(func.count())
                .select_from(Job)
                .where(Job.status == JobStatus.FAILED, Job.completed_at >= start)
            )
        )
        retrying = await count(
            job_scope(
                select(func.count()).select_from(Job).where(Job.status == JobStatus.RETRY_WAIT)
            )
        )
        backlog = await count(
            job_scope(
                select(func.count()).select_from(Job).where(Job.status == JobStatus.QUEUED)
            )
        )
        worker_scope = (
            select(func.count())
            .select_from(Worker)
            .where(Worker.status.in_([WorkerStatus.ONLINE, WorkerStatus.BUSY]))
        )
        capacity_statement = (
            select(
                func.coalesce(func.sum(Worker.max_concurrency), 0),
                func.coalesce(func.sum(Worker.active_jobs), 0),
            ).where(Worker.status.in_([WorkerStatus.ONLINE, WorkerStatus.BUSY]))
        )
        if owner_id is not None:
            worker_scope = worker_scope.where(Worker.owner_id == owner_id)
            capacity_statement = capacity_statement.where(Worker.owner_id == owner_id)
        active_workers = await count(worker_scope)
        capacity = (await self.session.execute(capacity_statement)).one()
        total_slots, used_slots = int(capacity[0]), int(capacity[1])
        duration_statement = (
            select(func.avg(JobAssignment.duration_ms)).where(
                JobAssignment.finished_at >= start,
                JobAssignment.duration_ms.is_not(None),
            )
        )
        if owner_id is not None:
            duration_statement = duration_statement.join(
                Job, Job.id == JobAssignment.job_id
            ).where(Job.owner_id == owner_id)
        avg_duration = await self.session.scalar(duration_statement)
        alert_statement = (
            select(func.count())
            .select_from(AlertInstance)
            .where(AlertInstance.state == AlertState.FIRING)
        )
        if owner_id is not None:
            alert_statement = alert_statement.where(
                AlertInstance.rule_id.in_(
                    select(AlertRule.id).where(AlertRule.owner_id == owner_id)
                )
            )
        active_alerts = await count(alert_statement)
        dead_letter_statement = select(func.count()).select_from(DeadLetterEntry)
        if owner_id is not None:
            dead_letter_statement = dead_letter_statement.join(
                Job, DeadLetterEntry.job_id == Job.id
            ).where(Job.owner_id == owner_id)
        dead_letters = await count(dead_letter_statement)
        terminal = completed + failed
        return ObservabilityOverview(
            window_seconds=window_seconds,
            jobs_submitted=submitted,
            jobs_completed=completed,
            jobs_failed=failed,
            jobs_retrying=retrying,
            success_rate=(completed / terminal * 100) if terminal else 0.0,
            failure_rate=(failed / terminal * 100) if terminal else 0.0,
            queue_backlog=backlog,
            active_workers=active_workers,
            worker_utilization=(used_slots / total_slots * 100) if total_slots else 0.0,
            avg_execution_ms=float(avg_duration or 0),
            active_alerts=active_alerts,
            dead_letter_count=dead_letters,
        )

    async def series(
        self,
        *,
        metric: str,
        window_seconds: int = 3600,
        bucket_seconds: int = 60,
        queue_id: uuid.UUID | None = None,
        task_type: str | None = None,
        owner_id: uuid.UUID | None = None,
    ) -> MetricSeries:
        now = await database_now(self.session)
        start = now - timedelta(seconds=window_seconds)
        job_filters = []
        if owner_id is not None:
            job_filters.append(Job.owner_id == owner_id)
        if queue_id is not None:
            job_filters.append(Job.queue_id == queue_id)
        if task_type:
            job_filters.append(Job.task_type == task_type)

        if metric in {"jobs_submitted", "jobs_completed", "jobs_failed"}:
            column = Job.created_at if metric == "jobs_submitted" else Job.completed_at
            conditions = [column >= start, *job_filters]
            if metric == "jobs_completed":
                conditions.append(Job.status == JobStatus.COMPLETED)
            elif metric == "jobs_failed":
                conditions.append(Job.status == JobStatus.FAILED)
            statement = (
                select(_bucket(column, bucket_seconds).label("bucket"), func.count())
                .where(*conditions)
                .group_by("bucket")
                .order_by("bucket")
            )
        elif metric == "retries":
            statement = (
                select(
                    _bucket(JobAssignment.claimed_at, bucket_seconds).label("bucket"),
                    func.count(),
                )
                .join(Job, Job.id == JobAssignment.job_id)
                .where(
                    JobAssignment.claimed_at >= start,
                    JobAssignment.attempt_number > 1,
                    *job_filters,
                )
                .group_by("bucket")
                .order_by("bucket")
            )
        elif metric == "dead_letters":
            statement = (
                select(
                    _bucket(DeadLetterEntry.dead_lettered_at, bucket_seconds).label("bucket"),
                    func.count(),
                )
                .join(Job, Job.id == DeadLetterEntry.job_id)
                .where(DeadLetterEntry.dead_lettered_at >= start, *job_filters)
                .group_by("bucket")
                .order_by("bucket")
            )
        elif metric == "execution_duration_avg_ms":
            statement = (
                select(
                    _bucket(JobAssignment.finished_at, bucket_seconds).label("bucket"),
                    func.avg(JobAssignment.duration_ms),
                )
                .join(Job, Job.id == JobAssignment.job_id)
                .where(
                    JobAssignment.finished_at >= start,
                    JobAssignment.duration_ms.is_not(None),
                    *job_filters,
                )
                .group_by("bucket")
                .order_by("bucket")
            )
        elif metric == "queue_wait_avg_ms":
            statement = (
                select(
                    _bucket(JobAssignment.claimed_at, bucket_seconds).label("bucket"),
                    func.avg(
                        func.extract("epoch", JobAssignment.claimed_at - Job.created_at) * 1000
                    ),
                )
                .join(Job, Job.id == JobAssignment.job_id)
                .where(JobAssignment.claimed_at >= start, *job_filters)
                .group_by("bucket")
                .order_by("bucket")
            )
        elif metric in {"api_requests", "api_avg_latency_ms", "api_error_rate"}:
            value: Any
            if metric == "api_requests":
                value = func.sum(ApiRequestRollup.request_count)
            elif metric == "api_avg_latency_ms":
                value = func.sum(ApiRequestRollup.duration_sum_ms) / func.nullif(
                    func.sum(ApiRequestRollup.request_count), 0
                )
            else:
                value = (
                    func.sum(ApiRequestRollup.error_count)
                    / func.nullif(func.sum(ApiRequestRollup.request_count), 0)
                    * 100
                )
            statement = (
                select(
                    _bucket(ApiRequestRollup.bucket_start, bucket_seconds).label("bucket"),
                    value,
                )
                .where(ApiRequestRollup.bucket_start >= start)
                .group_by("bucket")
                .order_by("bucket")
            )
        else:
            raise ValueError(f"Unsupported metric: {metric}")

        rows = (await self.session.execute(statement)).all()
        return MetricSeries(
            metric=metric,
            window_seconds=window_seconds,
            bucket_seconds=bucket_seconds,
            points=[MetricPoint(bucket=row[0], value=float(row[1] or 0)) for row in rows],
        )

    async def queue_health(
        self, *, window_seconds: int = 3600, owner_id: uuid.UUID | None = None
    ) -> list[QueueHealthRead]:
        now = await database_now(self.session)
        start = now - timedelta(seconds=window_seconds)
        queue_statement = select(Queue)
        if owner_id is not None:
            queue_statement = queue_statement.where(Queue.owner_id == owner_id)
        queues = list((await self.session.scalars(queue_statement.order_by(Queue.name))).all())

        def job_group(statement: Any) -> Any:
            if owner_id is not None:
                statement = statement.where(Job.owner_id == owner_id)
            return statement

        counts: dict[uuid.UUID, dict[str, int]] = {}
        for queue_id, status, count in (
            await self.session.execute(
                job_group(
                    select(Job.queue_id, Job.status, func.count()).group_by(
                        Job.queue_id, Job.status
                    )
                )
            )
        ).all():
            counts.setdefault(queue_id, {})[status.value] = count

        oldest = {
            queue_id: value
            for queue_id, value in (
                await self.session.execute(
                    job_group(
                        select(Job.queue_id, func.min(Job.created_at))
                        .where(Job.status == JobStatus.QUEUED)
                        .group_by(Job.queue_id)
                    )
                )
            ).all()
        }
        waits_statement = (
            select(
                Job.queue_id,
                func.avg(
                    func.extract("epoch", JobAssignment.claimed_at - Job.created_at) * 1000
                ),
            )
            .join(Job, Job.id == JobAssignment.job_id)
            .where(JobAssignment.claimed_at >= start)
            .group_by(Job.queue_id)
        )
        if owner_id is not None:
            waits_statement = waits_statement.where(Job.owner_id == owner_id)
        waits = {
            queue_id: float(value or 0)
            for queue_id, value in (await self.session.execute(waits_statement)).all()
        }
        completed = {
            queue_id: count
            for queue_id, count in (
                await self.session.execute(
                    job_group(
                        select(Job.queue_id, func.count())
                        .where(Job.status == JobStatus.COMPLETED, Job.completed_at >= start)
                        .group_by(Job.queue_id)
                    )
                )
            ).all()
        }
        failed = {
            queue_id: count
            for queue_id, count in (
                await self.session.execute(
                    job_group(
                        select(Job.queue_id, func.count())
                        .where(Job.status == JobStatus.FAILED, Job.completed_at >= start)
                        .group_by(Job.queue_id)
                    )
                )
            ).all()
        }
        capacity_statement = (
            select(
                worker_queue_subscriptions.c.queue_id,
                func.sum(Worker.max_concurrency - Worker.active_jobs),
            )
            .join(Worker, Worker.id == worker_queue_subscriptions.c.worker_id)
            .where(Worker.status.in_([WorkerStatus.ONLINE, WorkerStatus.BUSY]))
            .group_by(worker_queue_subscriptions.c.queue_id)
        )
        if owner_id is not None:
            capacity_statement = capacity_statement.where(Worker.owner_id == owner_id)
        capacity = {
            queue_id: int(value or 0)
            for queue_id, value in (await self.session.execute(capacity_statement)).all()
        }

        results: list[QueueHealthRead] = []
        for queue in queues:
            by_status = counts.get(queue.id, {})
            queued = by_status.get("QUEUED", 0)
            running = by_status.get("RUNNING", 0)
            retry_wait = by_status.get("RETRY_WAIT", 0)
            done = by_status.get("COMPLETED", 0)
            failures = by_status.get("FAILED", 0)
            oldest_wait = (
                max(0.0, (now - oldest[queue.id]).total_seconds()) if queue.id in oldest else None
            )
            terminal = completed.get(queue.id, 0) + failed.get(queue.id, 0)
            failure_rate = failed.get(queue.id, 0) / terminal * 100 if terminal else 0.0
            available = capacity.get(queue.id, 0)
            diagnostics: list[str] = []
            if queued > 0 and available == 0 and queue.is_active:
                diagnostics.append("No worker capacity is subscribed to this queue.")
            if queued > max(1, available) * 2:
                diagnostics.append("Backlog exceeds twice the available worker capacity.")
            if oldest_wait is not None and oldest_wait > 300:
                diagnostics.append("The oldest queued job has waited more than five minutes.")
            if failure_rate > 20:
                diagnostics.append("Failure rate exceeded 20% in the window.")
            if completed.get(queue.id, 0) < (queued + running) and queued > 0:
                diagnostics.append("Submission/backlog is outpacing completion.")
            results.append(
                QueueHealthRead(
                    queue_id=queue.id,
                    name=queue.name,
                    is_active=queue.is_active,
                    depth=sum(by_status.values()),
                    queued=queued,
                    running=running,
                    retry_wait=retry_wait,
                    completed=done,
                    failed=failures,
                    pending=by_status.get("PENDING", 0),
                    cancelled=by_status.get("CANCELLED", 0),
                    oldest_waiting_seconds=oldest_wait,
                    avg_wait_ms=waits.get(queue.id),
                    failure_rate=failure_rate,
                    throughput=completed.get(queue.id, 0),
                    available_capacity=available,
                    diagnostics=diagnostics,
                )
            )
        return results

    async def worker_health(
        self, *, window_seconds: int = 3600, owner_id: uuid.UUID | None = None
    ) -> list[WorkerHealthRead]:
        now = await database_now(self.session)
        start = now - timedelta(seconds=window_seconds)
        worker_statement = select(Worker)
        if owner_id is not None:
            worker_statement = worker_statement.where(Worker.owner_id == owner_id)
        workers = list((await self.session.scalars(worker_statement.order_by(Worker.name))).all())
        aggregates = {
            row[0]: row
            for row in (
                await self.session.execute(
                    select(
                        JobAssignment.worker_id,
                        func.count()
                        .filter(JobAssignment.status == AssignmentStatus.COMPLETED)
                        .label("completed"),
                        func.count()
                        .filter(JobAssignment.status == AssignmentStatus.FAILED)
                        .label("failed"),
                        func.avg(JobAssignment.duration_ms).label("avg_duration"),
                        func.count()
                        .filter(
                            JobAssignment.status.in_(
                                [AssignmentStatus.EXPIRED, AssignmentStatus.TIMED_OUT]
                            )
                        )
                        .label("disconnects"),
                    )
                    .where(JobAssignment.finished_at >= start)
                    .group_by(JobAssignment.worker_id)
                )
            ).all()
        }
        results = []
        for worker in workers:
            row = aggregates.get(worker.id)
            results.append(
                WorkerHealthRead(
                    id=worker.id,
                    name=worker.name,
                    status=worker.status.value,
                    active_jobs=worker.active_jobs,
                    max_concurrency=worker.max_concurrency,
                    utilization=(
                        worker.active_jobs / worker.max_concurrency * 100
                        if worker.max_concurrency
                        else 0
                    ),
                    available_capacity=max(0, worker.max_concurrency - worker.active_jobs),
                    completed=int(row.completed) if row else 0,
                    failed=int(row.failed) if row else 0,
                    avg_duration_ms=float(row.avg_duration) if row and row.avg_duration else None,
                    disconnects=int(row.disconnects) if row else 0,
                    last_heartbeat_at=worker.last_heartbeat_at,
                )
            )
        return results

    async def workflow_health(
        self, *, window_seconds: int = 3600, owner_id: uuid.UUID | None = None
    ) -> WorkflowHealthRead:
        now = await database_now(self.session)
        start = now - timedelta(seconds=window_seconds)
        workflow_status_statement = select(Workflow.status, func.count()).group_by(
            Workflow.status
        )
        if owner_id is not None:
            workflow_status_statement = workflow_status_statement.where(
                Workflow.owner_id == owner_id
            )
        status_counts = {
            status.value: count
            for status, count in (await self.session.execute(workflow_status_statement)).all()
        }
        execution_statement = select(
            func.count().filter(WorkflowExecution.started_at >= start),
            func.count().filter(
                WorkflowExecution.status == WorkflowExecutionStatus.COMPLETED,
                WorkflowExecution.completed_at >= start,
            ),
            func.count().filter(
                WorkflowExecution.status == WorkflowExecutionStatus.FAILED,
                WorkflowExecution.completed_at >= start,
            ),
            func.count().filter(
                WorkflowExecution.status == WorkflowExecutionStatus.CANCELLED,
                WorkflowExecution.completed_at >= start,
            ),
            func.avg(
                func.extract(
                    "epoch", WorkflowExecution.completed_at - WorkflowExecution.started_at
                )
                * 1000
            ).filter(WorkflowExecution.completed_at.is_not(None)),
        )
        if owner_id is not None:
            execution_statement = execution_statement.join(
                Workflow, Workflow.id == WorkflowExecution.workflow_id
            ).where(Workflow.owner_id == owner_id)
        rows = (await self.session.execute(execution_statement)).one()
        return WorkflowHealthRead(
            status_counts=status_counts,
            executions_started=int(rows[0] or 0),
            executions_completed=int(rows[1] or 0),
            executions_failed=int(rows[2] or 0),
            executions_cancelled=int(rows[3] or 0),
            avg_duration_ms=float(rows[4]) if rows[4] is not None else None,
        )

    async def api_performance(self, *, window_seconds: int = 3600) -> ApiPerformanceRead:
        now = await database_now(self.session)
        start = now - timedelta(seconds=window_seconds)
        rows = (
            await self.session.execute(
                select(
                    ApiRequestRollup.path_group,
                    func.sum(ApiRequestRollup.request_count),
                    func.sum(ApiRequestRollup.error_count),
                    func.sum(ApiRequestRollup.duration_sum_ms),
                )
                .where(ApiRequestRollup.bucket_start >= start)
                .group_by(ApiRequestRollup.path_group)
                .order_by(func.sum(ApiRequestRollup.request_count).desc())
                .limit(50)
            )
        ).all()
        paths = []
        total_requests = total_errors = 0
        total_duration = 0.0
        for path, requests, errors, duration in rows:
            requests = int(requests or 0)
            errors = int(errors or 0)
            duration = float(duration or 0)
            total_requests += requests
            total_errors += errors
            total_duration += duration
            paths.append(
                ApiPathPerformance(
                    path_group=path,
                    requests=requests,
                    errors=errors,
                    error_rate=(errors / requests * 100) if requests else 0,
                    avg_latency_ms=(duration / requests) if requests else 0,
                )
            )
        return ApiPerformanceRead(
            window_seconds=window_seconds,
            requests=total_requests,
            errors=total_errors,
            error_rate=(total_errors / total_requests * 100) if total_requests else 0,
            avg_latency_ms=(total_duration / total_requests) if total_requests else 0,
            paths=paths,
        )

    async def health(self) -> SystemHealthRead:
        now = await database_now(self.session)
        components: list[ComponentHealthRead] = []

        database_started = asyncio.get_running_loop().time()
        try:
            await self.session.execute(text("SELECT 1"))
            components.append(
                ComponentHealthRead(
                    name="database",
                    status="healthy",
                    latency_ms=round(
                        (asyncio.get_running_loop().time() - database_started) * 1000, 2
                    ),
                )
            )
        except Exception as exc:  # noqa: BLE001 - health must report failures
            components.append(
                ComponentHealthRead(name="database", status="unhealthy", detail=str(exc))
            )

        redis_started = asyncio.get_running_loop().time()
        try:
            await asyncio.wait_for(redis_client.ping(), timeout=settings.dependency_timeout_seconds)
            components.append(
                ComponentHealthRead(
                    name="redis",
                    status="healthy",
                    latency_ms=round((asyncio.get_running_loop().time() - redis_started) * 1000, 2),
                )
            )
        except Exception as exc:  # noqa: BLE001 - health must report failures
            components.append(
                ComponentHealthRead(name="redis", status="unhealthy", detail=str(exc))
            )

        heartbeat = await get_heartbeat(self.session, "maintenance")
        stale_after = max(60, settings.worker_reaper_interval_seconds * 3)
        if heartbeat is None:
            components.append(
                ComponentHealthRead(
                    name="maintenance",
                    status="degraded",
                    detail="No maintenance heartbeat has been recorded.",
                )
            )
        else:
            age = (now - heartbeat.last_seen_at).total_seconds()
            components.append(
                ComponentHealthRead(
                    name="maintenance",
                    status="healthy" if age <= stale_after else "degraded",
                    detail=f"Last ran {int(age)} seconds ago.",
                )
            )

        online_workers = int(
            await self.session.scalar(
                select(func.count())
                .select_from(Worker)
                .where(Worker.status.in_([WorkerStatus.ONLINE, WorkerStatus.BUSY]))
            )
            or 0
        )
        components.append(
            ComponentHealthRead(
                name="worker_infrastructure",
                status="healthy" if online_workers else "degraded",
                detail=f"{online_workers} online worker(s).",
            )
        )

        observability_tables = (
            await self.session.execute(
                text(
                    "SELECT to_regclass('public.trace_spans'), "
                    "to_regclass('public.job_logs'), "
                    "to_regclass('public.api_request_rollups')"
                )
            )
        ).one()
        observability_ok = all(item is not None for item in observability_tables)
        components.append(
            ComponentHealthRead(
                name="observability_storage",
                status="healthy" if observability_ok else "unhealthy",
                detail=None if observability_ok else "Telemetry tables are missing.",
            )
        )

        if any(component.status == "unhealthy" for component in components):
            overall = "unhealthy"
        elif any(component.status == "degraded" for component in components):
            overall = "degraded"
        else:
            overall = "healthy"
        return SystemHealthRead(status=overall, generated_at=now, components=components)
