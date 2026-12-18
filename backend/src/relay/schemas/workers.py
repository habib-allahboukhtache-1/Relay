import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator

from relay.models.worker_status import WorkerStatus
from relay.schemas.common import Page

MAX_WORKER_CONCURRENCY = 64


class WorkerRegister(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    hostname: str = Field(min_length=1, max_length=255)
    version: str = Field(min_length=1, max_length=50)
    supported_queues: list[str] = Field(min_length=1, max_length=32)
    max_concurrency: int = Field(default=1, ge=1, le=MAX_WORKER_CONCURRENCY)
    metadata: dict[str, JsonValue] | None = None

    @field_validator("supported_queues")
    @classmethod
    def queue_names_are_unique(cls, value: list[str]) -> list[str]:
        cleaned = [name.strip() for name in value]
        if any(not name for name in cleaned):
            raise ValueError("Queue names cannot be empty.")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Queue names must be unique.")
        return cleaned


class WorkerRegistration(BaseModel):
    worker_id: uuid.UUID
    name: str
    token: str
    status: WorkerStatus
    heartbeat_interval_seconds: int
    lease_seconds: int
    max_concurrency: int
    supported_queues: list[str]


class WorkerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    hostname: str
    version: str
    status: WorkerStatus
    max_concurrency: int
    active_jobs: int
    available_capacity: int
    supported_queues: list[str] = Field(validation_alias="supported_queue_names")
    metadata: dict[str, JsonValue] | None = Field(default=None, validation_alias="worker_metadata")
    draining_requested: bool
    registered_at: datetime
    last_heartbeat_at: datetime | None
    last_activity_at: datetime | None
    deregistered_at: datetime | None
    created_at: datetime
    updated_at: datetime


class WorkerPage(Page[WorkerRead]):
    pass


class WorkerHeartbeat(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active_assignment_ids: list[uuid.UUID] | None = Field(default=None, max_length=64)


class WorkerHeartbeatResponse(BaseModel):
    worker_id: uuid.UUID
    status: WorkerStatus
    active_jobs: int
    available_capacity: int
    drain_requested: bool
    cancelled_assignment_ids: list[uuid.UUID] = Field(default_factory=list)
    lease_seconds: int
    lease_expires_at: datetime
    server_time: datetime
