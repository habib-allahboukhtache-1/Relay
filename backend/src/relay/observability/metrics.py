"""Prometheus metrics for Relay.

All labels must be bounded. Never use job IDs, worker IDs, request IDs, or
other unbounded identifiers as metric labels.
"""

import asyncio
import time
from typing import Any

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    PlatformCollector,
    ProcessCollector,
    generate_latest,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.dead_letter import DeadLetterEntry
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.models.worker import Worker
from relay.models.worker_status import WorkerStatus
from relay.models.workflow import (
    WorkflowExecution,
    WorkflowExecutionStatus,
)

_REGISTRY = CollectorRegistry(auto_describe=True)
ProcessCollector(registry=_REGISTRY, namespace="relay")
PlatformCollector(registry=_REGISTRY)

_START = time.monotonic()
PROCESS_UPTIME = Gauge(
    "relay_process_uptime_seconds",
    "Seconds since the Relay process started.",
    registry=_REGISTRY,
)
PROCESS_UPTIME.set_function(lambda: time.monotonic() - _START)

EVENT_LOOP_LAG = Gauge(
    "relay_event_loop_lag_seconds",
    "Observed asyncio event loop scheduling lag.",
    registry=_REGISTRY,
)

JOBS_SUBMITTED = Counter(
    "relay_jobs_submitted_total",
    "Jobs accepted by the control plane.",
    ["queue", "task_type"],
    registry=_REGISTRY,
)
JOBS_STARTED = Counter(
    "relay_jobs_started_total",
    "Jobs claimed for execution.",
    ["queue", "task_type"],
    registry=_REGISTRY,
)
JOBS_COMPLETED = Counter(
    "relay_jobs_completed_total",
    "Jobs completed successfully.",
    ["queue", "task_type"],
    registry=_REGISTRY,
)
JOBS_FAILED = Counter(
    "relay_jobs_failed_total",
    "Job attempts that ended in failure.",
    ["queue", "task_type", "category"],
    registry=_REGISTRY,
)
JOBS_RETRIED = Counter(
    "relay_jobs_retried_total",
    "Jobs scheduled for another attempt.",
    ["queue", "task_type"],
    registry=_REGISTRY,
)
JOBS_CANCELLED = Counter(
    "relay_jobs_cancelled_total",
    "Jobs cancelled.",
    ["queue"],
    registry=_REGISTRY,
)
JOBS_DEAD_LETTERED = Counter(
    "relay_jobs_dead_lettered_total",
    "Jobs moved to a dead-letter disposition.",
    ["queue", "reason"],
    registry=_REGISTRY,
)

JOB_EXECUTION_DURATION = Histogram(
    "relay_job_execution_duration_seconds",
    "Worker-reported job execution duration.",
    ["queue", "task_type", "outcome"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 300),
    registry=_REGISTRY,
)
JOB_QUEUE_WAIT = Histogram(
    "relay_job_queue_wait_seconds",
    "Time from job creation to worker claim.",
    ["queue"],
    buckets=(0.01, 0.05, 0.1, 0.5, 1, 5, 15, 60, 300, 3600),
    registry=_REGISTRY,
)

API_REQUESTS = Counter(
    "relay_api_requests_total",
    "HTTP API requests.",
    ["method", "path", "status"],
    registry=_REGISTRY,
)
API_REQUEST_DURATION = Histogram(
    "relay_api_request_duration_seconds",
    "HTTP API request duration.",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
    registry=_REGISTRY,
)

WORKER_REGISTRATIONS = Counter(
    "relay_worker_registrations_total",
    "Worker registrations and takeovers.",
    registry=_REGISTRY,
)
WEBHOOK_DELIVERIES = Counter(
    "relay_webhook_deliveries_total",
    "Webhook delivery outcomes.",
    ["status"],
    registry=_REGISTRY,
)
WORKFLOW_EXECUTIONS = Counter(
    "relay_workflow_executions_total",
    "Workflow execution final outcomes.",
    ["status"],
    registry=_REGISTRY,
)
SCHEDULE_OCCURRENCES = Counter(
    "relay_schedule_occurrences_total",
    "Recurring schedule occurrences handled.",
    ["status"],
    registry=_REGISTRY,
)
SCHEDULER_DURATION = Histogram(
    "relay_scheduler_processing_duration_seconds",
    "Time spent processing due schedules.",
    buckets=(0.005, 0.01, 0.05, 0.1, 0.5, 1, 5, 10),
    registry=_REGISTRY,
)
WEBHOOK_DELIVERY_DURATION = Histogram(
    "relay_webhook_delivery_duration_seconds",
    "Webhook HTTP delivery duration.",
    ["status"],
    buckets=(0.01, 0.05, 0.1, 0.5, 1, 5, 10, 30),
    registry=_REGISTRY,
)
WORKFLOW_DURATION = Histogram(
    "relay_workflow_duration_seconds",
    "Workflow execution duration.",
    ["status"],
    buckets=(0.1, 0.5, 1, 5, 15, 60, 300, 3600),
    registry=_REGISTRY,
)

QUEUE_DEPTH = Gauge(
    "relay_queue_depth",
    "Current jobs by queue and status.",
    ["queue", "status"],
    registry=_REGISTRY,
)
WORKERS = Gauge(
    "relay_workers",
    "Registered workers by status.",
    ["status"],
    registry=_REGISTRY,
)
RUNNING_JOBS = Gauge("relay_running_jobs", "Jobs currently in RUNNING state.", registry=_REGISTRY)
AVAILABLE_CAPACITY = Gauge(
    "relay_worker_capacity_available",
    "Unused worker execution slots.",
    registry=_REGISTRY,
)
RETRY_WAIT_JOBS = Gauge("relay_retry_wait_jobs", "Jobs waiting for a retry.", registry=_REGISTRY)
DEAD_LETTER_ENTRIES = Gauge("relay_dead_letter_entries", "Dead-letter entries.", registry=_REGISTRY)
ACTIVE_WORKFLOW_EXECUTIONS = Gauge(
    "relay_active_workflow_executions",
    "Workflow executions in RUNNING or PAUSED state.",
    registry=_REGISTRY,
)
PENDING_SCHEDULED_JOBS = Gauge(
    "relay_pending_scheduled_jobs",
    "PENDING jobs awaiting a scheduled time or dependency.",
    registry=_REGISTRY,
)


def record_job_submitted(queue: str, task_type: str) -> None:
    JOBS_SUBMITTED.labels(queue=queue, task_type=task_type).inc()


def record_job_started(queue: str, task_type: str, wait_seconds: float) -> None:
    JOBS_STARTED.labels(queue=queue, task_type=task_type).inc()
    JOB_QUEUE_WAIT.labels(queue=queue).observe(max(0.0, wait_seconds))


def record_job_completed(queue: str, task_type: str, duration_seconds: float) -> None:
    JOBS_COMPLETED.labels(queue=queue, task_type=task_type).inc()
    JOB_EXECUTION_DURATION.labels(queue=queue, task_type=task_type, outcome="COMPLETED").observe(
        max(0.0, duration_seconds)
    )


def record_job_failed(
    queue: str, task_type: str, category: str, duration_seconds: float = 0
) -> None:
    JOBS_FAILED.labels(queue=queue, task_type=task_type, category=category).inc()
    JOB_EXECUTION_DURATION.labels(queue=queue, task_type=task_type, outcome=category).observe(
        max(0.0, duration_seconds)
    )


def record_job_retried(queue: str, task_type: str) -> None:
    JOBS_RETRIED.labels(queue=queue, task_type=task_type).inc()


def record_job_cancelled(queue: str) -> None:
    JOBS_CANCELLED.labels(queue=queue).inc()


def record_job_dead_lettered(queue: str, reason: str) -> None:
    JOBS_DEAD_LETTERED.labels(queue=queue, reason=reason).inc()


def record_api_request(
    method: str, path_template: str, status_code: int, duration_seconds: float
) -> None:
    API_REQUESTS.labels(method=method, path=path_template, status=str(status_code)).inc()
    API_REQUEST_DURATION.labels(method=method, path=path_template).observe(
        max(0.0, duration_seconds)
    )


def record_worker_registration() -> None:
    WORKER_REGISTRATIONS.inc()


def record_webhook_delivery(status: str, duration_seconds: float) -> None:
    WEBHOOK_DELIVERIES.labels(status=status).inc()
    WEBHOOK_DELIVERY_DURATION.labels(status=status).observe(max(0.0, duration_seconds))


def record_workflow_execution(status: str, duration_seconds: float) -> None:
    WORKFLOW_EXECUTIONS.labels(status=status).inc()
    WORKFLOW_DURATION.labels(status=status).observe(max(0.0, duration_seconds))


def record_schedule_occurrence(status: str) -> None:
    SCHEDULE_OCCURRENCES.labels(status=status).inc()


def record_scheduler_duration(duration_seconds: float) -> None:
    SCHEDULER_DURATION.observe(max(0.0, duration_seconds))


async def refresh_runtime_gauges(session: AsyncSession) -> None:
    """Refresh gauges from authoritative PostgreSQL state."""

    QUEUE_DEPTH.clear()
    queue_rows = (
        await session.execute(
            select(Queue.name, Job.status, func.count())
            .join(Job, Job.queue_id == Queue.id)
            .group_by(Queue.name, Job.status)
        )
    ).all()
    for queue_name, job_status, job_count in queue_rows:
        QUEUE_DEPTH.labels(queue=queue_name, status=job_status.value).set(job_count)

    WORKERS.clear()
    worker_rows = (
        await session.execute(select(Worker.status, func.count()).group_by(Worker.status))
    ).all()
    for worker_status, worker_count in worker_rows:
        WORKERS.labels(status=worker_status.value).set(worker_count)

    async def scalar_count(statement: Any) -> int:
        return int(await session.scalar(statement) or 0)

    RUNNING_JOBS.set(
        await scalar_count(
            select(func.count()).select_from(Job).where(Job.status == JobStatus.RUNNING)
        )
    )
    AVAILABLE_CAPACITY.set(
        await scalar_count(
            select(func.coalesce(func.sum(Worker.max_concurrency - Worker.active_jobs), 0))
            .select_from(Worker)
            .where(Worker.status.in_([WorkerStatus.ONLINE, WorkerStatus.BUSY]))
        )
    )
    RETRY_WAIT_JOBS.set(
        await scalar_count(
            select(func.count()).select_from(Job).where(Job.status == JobStatus.RETRY_WAIT)
        )
    )
    DEAD_LETTER_ENTRIES.set(await scalar_count(select(func.count()).select_from(DeadLetterEntry)))
    ACTIVE_WORKFLOW_EXECUTIONS.set(
        await scalar_count(
            select(func.count())
            .select_from(WorkflowExecution)
            .where(
                WorkflowExecution.status.in_(
                    [WorkflowExecutionStatus.RUNNING, WorkflowExecutionStatus.PAUSED]
                )
            )
        )
    )
    PENDING_SCHEDULED_JOBS.set(
        await scalar_count(
            select(func.count()).select_from(Job).where(Job.status == JobStatus.PENDING)
        )
    )


def render_metrics() -> tuple[bytes, str]:
    return generate_latest(_REGISTRY), CONTENT_TYPE_LATEST


async def event_loop_lag_loop() -> None:
    while True:
        started = time.monotonic()
        await asyncio.sleep(1)
        lag = max(0.0, (time.monotonic() - started) - 1.0)
        EVENT_LOOP_LAG.set(lag)


def registry() -> CollectorRegistry:
    return _REGISTRY
