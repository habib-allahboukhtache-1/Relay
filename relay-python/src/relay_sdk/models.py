from datetime import datetime
from typing import Any, Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class RelayModel(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class Page(RelayModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class Job(RelayModel):
    id: UUID
    name: str
    task_type: str
    queue_id: UUID
    status: str
    priority: int
    payload: Any = None
    metadata: dict[str, Any] | None = None
    attempt_count: int = 0
    retry_policy: dict[str, Any] = Field(default_factory=dict)
    next_retry_at: datetime | None = None
    cancel_requested_at: datetime | None = None
    failure_reason: str | None = None
    result: Any = None
    error: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class Queue(RelayModel):
    id: UUID
    name: str
    description: str | None = None
    is_active: bool
    default_priority: int
    default_timeout_seconds: int | None = None
    default_retry_policy: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class QueueStats(RelayModel):
    queue_id: UUID
    name: str
    is_active: bool
    total_jobs: int
    counts: dict[str, int]


class Worker(RelayModel):
    id: UUID
    name: str
    hostname: str
    version: str
    status: str
    max_concurrency: int
    active_jobs: int
    available_capacity: int
    supported_queues: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] | None = None
    draining_requested: bool = False
    registered_at: datetime
    last_heartbeat_at: datetime | None = None
    deregistered_at: datetime | None = None


class Assignment(RelayModel):
    id: UUID
    job_id: UUID
    worker_id: UUID
    attempt_number: int
    status: str
    claimed_at: datetime
    lease_expires_at: datetime
    deadline_at: datetime | None = None
    finished_at: datetime | None = None
    failure_reason: str | None = None
    error_category: str | None = None
    duration_ms: int | None = None
    execution_metadata: dict[str, Any] | None = None
    result: Any = None
    error: dict[str, Any] | None = None


class ClaimedJob(RelayModel):
    assignment_id: UUID
    fencing_token: UUID
    claimed_at: datetime
    lease_expires_at: datetime
    job: Job


class Schedule(RelayModel):
    id: UUID
    name: str
    queue_id: UUID
    task_type: str
    kind: str
    interval_seconds: int | None = None
    cron_expression: str | None = None
    timezone: str = "UTC"
    next_run_at: datetime
    last_run_at: datetime | None = None
    enabled: bool
    misfire_policy: str
    catch_up_limit: int
    execution_count: int
    created_at: datetime
    updated_at: datetime


class ScheduleExecution(RelayModel):
    id: UUID
    schedule_id: UUID
    occurrence_at: datetime
    job_id: UUID | None = None
    status: str
    misfired: bool
    missed_count: int
    created_at: datetime


class Workflow(RelayModel):
    id: UUID
    name: str
    description: str | None = None
    status: str
    failure_strategy: str
    latest_version: int
    created_at: datetime
    updated_at: datetime


class WorkflowExecution(RelayModel):
    id: UUID
    workflow_id: UUID
    workflow_version_id: UUID
    version_number: int
    status: str
    failure_strategy: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    paused_at: datetime | None = None
    cancelled_at: datetime | None = None
    failure_reason: str | None = None
    error: dict[str, Any] | None = None


class WorkflowStepExecution(RelayModel):
    id: UUID
    workflow_execution_id: UUID
    step_id: str
    name: str
    task_type: str
    status: str
    optional: bool = False
    job_id: UUID | None = None
    condition_result: bool | None = None
    output: Any = None
    error: dict[str, Any] | None = None
    scheduled_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


class WorkflowExecutionDetail(RelayModel):
    execution: WorkflowExecution
    definition: dict[str, Any]
    steps: list[WorkflowStepExecution]


class DeadLetter(RelayModel):
    id: UUID
    job_id: UUID
    reason: str
    final_failure_reason: str | None = None
    error_category: str | None = None
    dead_lettered_at: datetime
    requeued_job_id: UUID | None = None
    discarded_at: datetime | None = None


class Webhook(RelayModel):
    id: UUID
    name: str
    url: str
    events: list[str]
    enabled: bool
    timeout_seconds: int
    max_attempts: int
    last_success_at: datetime | None = None
    last_failure_at: datetime | None = None
    created_at: datetime


class WebhookCreated(Webhook):
    secret: str


class WebhookDelivery(RelayModel):
    id: UUID
    endpoint_id: UUID
    event_id: UUID
    event_type: str
    payload: dict[str, Any]
    status: str
    attempt_count: int
    next_attempt_at: datetime | None = None
    last_attempt_at: datetime | None = None
    delivered_at: datetime | None = None
    response_status: int | None = None
    error: str | None = None


class ApiKey(RelayModel):
    id: UUID
    name: str
    key_prefix: str
    scopes: list[str]
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None
    created_at: datetime


class ApiKeyCreated(ApiKey):
    secret: str
