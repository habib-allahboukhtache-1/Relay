import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator, model_validator

from relay.domain.retry import RetryPolicy
from relay.domain.scheduling import validate_cron, validate_timezone
from relay.models.schedule import MisfirePolicy, ScheduleExecutionStatus, ScheduleKind
from relay.schemas.common import Page


class ScheduleCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    queue_id: uuid.UUID
    task_type: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    payload: JsonValue = Field(default_factory=dict)
    metadata: dict[str, JsonValue] | None = None
    priority: int | None = Field(default=None, ge=0, le=100)
    timeout_seconds: int | None = Field(default=None, ge=1, le=86_400)
    retry_policy: RetryPolicy | None = None
    kind: ScheduleKind
    interval_seconds: int | None = Field(default=None, ge=1, le=31_536_000)
    cron_expression: str | None = Field(default=None, max_length=128)
    timezone: str = Field(default="UTC", max_length=64)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    enabled: bool = True
    misfire_policy: MisfirePolicy = MisfirePolicy.RUN_ONCE
    catch_up_limit: int = Field(default=100, ge=1, le=1000)

    @field_validator("timezone")
    @classmethod
    def timezone_is_known(cls, value: str) -> str:
        return validate_timezone(value)

    @field_validator("cron_expression")
    @classmethod
    def cron_is_valid(cls, value: str | None) -> str | None:
        return validate_cron(value) if value is not None else None

    @field_validator("starts_at", "ends_at")
    @classmethod
    def timestamps_are_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("Schedule timestamps must include a timezone.")
        return value

    @model_validator(mode="after")
    def expression_matches_kind(self) -> "ScheduleCreate":
        if self.kind is ScheduleKind.INTERVAL:
            if self.interval_seconds is None:
                raise ValueError("interval_seconds is required for an INTERVAL schedule.")
            if self.cron_expression is not None:
                raise ValueError("cron_expression is only valid for a CRON schedule.")
        else:
            if self.cron_expression is None:
                raise ValueError("cron_expression is required for a CRON schedule.")
            if self.interval_seconds is not None:
                raise ValueError("interval_seconds is only valid for an INTERVAL schedule.")
        if (
            self.ends_at is not None
            and self.starts_at is not None
            and self.ends_at <= self.starts_at
        ):
            raise ValueError("ends_at must be after starts_at.")
        return self


class ScheduleUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    queue_id: uuid.UUID | None = None
    task_type: str | None = Field(
        default=None, min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$"
    )
    payload: JsonValue | None = None
    metadata: dict[str, JsonValue] | None = None
    priority: int | None = Field(default=None, ge=0, le=100)
    timeout_seconds: int | None = Field(default=None, ge=1, le=86_400)
    retry_policy: RetryPolicy | None = None
    kind: ScheduleKind | None = None
    interval_seconds: int | None = Field(default=None, ge=1, le=31_536_000)
    cron_expression: str | None = Field(default=None, max_length=128)
    timezone: str | None = Field(default=None, max_length=64)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    enabled: bool | None = None
    misfire_policy: MisfirePolicy | None = None
    catch_up_limit: int | None = Field(default=None, ge=1, le=1000)

    @field_validator("timezone")
    @classmethod
    def timezone_is_known(cls, value: str | None) -> str | None:
        return validate_timezone(value) if value is not None else None

    @field_validator("cron_expression")
    @classmethod
    def cron_is_valid(cls, value: str | None) -> str | None:
        return validate_cron(value) if value is not None else None

    @field_validator("starts_at", "ends_at")
    @classmethod
    def timestamps_are_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("Schedule timestamps must include a timezone.")
        return value


class ScheduleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    queue_id: uuid.UUID
    task_type: str
    payload: JsonValue
    metadata: dict[str, JsonValue] | None = Field(default=None, validation_alias="job_metadata")
    priority: int | None
    timeout_seconds: int | None
    retry_policy: RetryPolicy | None
    kind: ScheduleKind
    interval_seconds: int | None
    cron_expression: str | None
    timezone: str
    starts_at: datetime | None
    ends_at: datetime | None
    next_run_at: datetime
    last_run_at: datetime | None
    enabled: bool
    misfire_policy: MisfirePolicy
    catch_up_limit: int
    execution_count: int
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SchedulePage(Page[ScheduleRead]):
    pass


class ScheduleExecutionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    schedule_id: uuid.UUID
    occurrence_at: datetime
    job_id: uuid.UUID | None
    status: ScheduleExecutionStatus
    misfired: bool
    missed_count: int
    created_at: datetime


class ScheduleExecutionPage(Page[ScheduleExecutionRead]):
    pass


class ScheduleOccurrences(BaseModel):
    occurrences: list[datetime]
