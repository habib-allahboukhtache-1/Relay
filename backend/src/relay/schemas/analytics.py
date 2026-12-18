import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MetricPoint(BaseModel):
    bucket: datetime
    value: float


class MetricSeries(BaseModel):
    metric: str
    window_seconds: int
    bucket_seconds: int
    points: list[MetricPoint]


class MetricCatalogItem(BaseModel):
    name: str
    description: str
    unit: str


class ObservabilityOverview(BaseModel):
    window_seconds: int
    jobs_submitted: int
    jobs_completed: int
    jobs_failed: int
    jobs_retrying: int
    success_rate: float
    failure_rate: float
    queue_backlog: int
    active_workers: int
    worker_utilization: float
    avg_execution_ms: float
    active_alerts: int
    dead_letter_count: int


class QueueHealthRead(BaseModel):
    queue_id: uuid.UUID
    name: str
    is_active: bool
    depth: int
    queued: int
    running: int
    retry_wait: int
    completed: int
    failed: int
    pending: int
    cancelled: int
    oldest_waiting_seconds: float | None
    avg_wait_ms: float | None
    failure_rate: float
    throughput: int
    available_capacity: int
    diagnostics: list[str]


class WorkerHealthRead(BaseModel):
    id: uuid.UUID
    name: str
    status: str
    active_jobs: int
    max_concurrency: int
    utilization: float
    available_capacity: int
    completed: int
    failed: int
    avg_duration_ms: float | None
    disconnects: int
    last_heartbeat_at: datetime | None


class WorkflowHealthRead(BaseModel):
    status_counts: dict[str, int]
    executions_started: int
    executions_completed: int
    executions_failed: int
    executions_cancelled: int
    avg_duration_ms: float | None


class ApiPathPerformance(BaseModel):
    path_group: str
    requests: int
    errors: int
    error_rate: float
    avg_latency_ms: float


class ApiPerformanceRead(BaseModel):
    window_seconds: int
    requests: int
    errors: int
    error_rate: float
    avg_latency_ms: float
    paths: list[ApiPathPerformance]


class ComponentHealthRead(BaseModel):
    name: str
    status: str
    detail: str | None = None
    latency_ms: float | None = None


class SystemHealthRead(BaseModel):
    status: str
    generated_at: datetime
    components: list[ComponentHealthRead] = Field(default_factory=list)


class TraceSummary(BaseModel):
    trace_id: str
    started_at: datetime
    ended_at: datetime
    duration_ms: int
    span_count: int
    error_count: int
    root_name: str
    service: str


class TraceListPage(BaseModel):
    items: list[TraceSummary]
    total: int
    limit: int
    offset: int


class TraceSpanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    service: str
    component: str | None
    kind: str
    status: str
    start_time: datetime
    end_time: datetime
    duration_ms: int
    attributes: dict[str, object]
    created_at: datetime


class TraceDetail(BaseModel):
    trace_id: str
    spans: list[TraceSpanRead]
