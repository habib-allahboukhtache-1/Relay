import json
import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator, model_validator

from relay.domain.retry import RetryPolicy
from relay.models.dependency import DependencyCondition, DependencyState
from relay.models.job_status import JobStatus
from relay.schemas.common import Page

MAX_PAYLOAD_BYTES = 256 * 1024


class JobOrder(StrEnum):
    CREATED_DESC = "created_desc"
    PRIORITY = "priority"
    RETRY_DUE = "retry_due"


class JobCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    task_type: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    queue_id: uuid.UUID
    payload: JsonValue = Field(default_factory=dict)
    metadata: dict[str, JsonValue] | None = None
    priority: int | None = Field(default=None, ge=0, le=100)
    scheduled_at: datetime | None = None
    timeout_seconds: int | None = Field(default=None, ge=1, le=86_400)
    retry_policy: RetryPolicy | None = None
    external_reference_id: str | None = Field(default=None, max_length=255)

    @field_validator("scheduled_at")
    @classmethod
    def scheduled_at_must_be_timezone_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("scheduled_at must include a timezone.")
        return value

    @model_validator(mode="after")
    def payload_must_fit_limit(self) -> "JobCreate":
        encoded = json.dumps(self.payload, ensure_ascii=False, separators=(",", ":"))
        if len(encoded.encode("utf-8")) > MAX_PAYLOAD_BYTES:
            raise ValueError(f"payload must be at most {MAX_PAYLOAD_BYTES} bytes of JSON.")
        return self


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID | None = None
    name: str
    task_type: str
    queue_id: uuid.UUID
    external_reference_id: str | None
    payload: JsonValue
    metadata: dict[str, JsonValue] | None = Field(default=None, validation_alias="job_metadata")
    priority: int
    status: JobStatus
    scheduled_at: datetime | None
    timeout_seconds: int | None
    retry_policy: RetryPolicy
    attempt_count: int
    next_retry_at: datetime | None
    cancel_requested_at: datetime | None
    idempotency_key: str | None
    replayed_from_job_id: uuid.UUID | None
    dependency_condition: DependencyCondition
    dependency_state: DependencyState
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    duration_ms: int | None
    result: JsonValue | None
    error: dict[str, JsonValue] | None
    failure_reason: str | None


class JobPage(Page[JobRead]):
    pass


class RetryPolicyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retry_policy: RetryPolicy
