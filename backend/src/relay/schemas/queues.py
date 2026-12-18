import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from relay.domain.retry import RetryPolicy
from relay.models.job_status import JobStatus
from relay.schemas.common import Page


class QueueCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    description: str | None = Field(default=None, max_length=1000)
    default_priority: int = Field(default=0, ge=0, le=100)
    default_timeout_seconds: int | None = Field(default=None, ge=1, le=86_400)
    default_retry_policy: RetryPolicy | None = None


class QueueUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str | None = Field(
        default=None, min_length=1, max_length=100, pattern=r"^[a-z0-9][a-z0-9_-]*$"
    )
    description: str | None = Field(default=None, max_length=1000)
    default_priority: int | None = Field(default=None, ge=0, le=100)
    default_timeout_seconds: int | None = Field(default=None, ge=1, le=86_400)
    default_retry_policy: RetryPolicy | None = None

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "QueueUpdate":
        for field in ("name", "default_priority", "default_retry_policy"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class QueueRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    is_active: bool
    default_priority: int
    default_timeout_seconds: int | None
    default_retry_policy: RetryPolicy
    created_at: datetime
    updated_at: datetime


class QueuePage(Page[QueueRead]):
    pass


class QueueStats(BaseModel):
    queue_id: uuid.UUID
    name: str
    is_active: bool
    total_jobs: int
    counts: dict[JobStatus, int]
