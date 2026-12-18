import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from relay.schemas.common import Page


class JobLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    assignment_id: uuid.UUID | None
    worker_id: uuid.UUID | None
    source: str
    level: str
    message: str
    context: dict[str, JsonValue]
    trace_id: str | None
    event_time: datetime | None
    created_at: datetime


class JobLogPage(Page[JobLogRead]):
    pass


class TaskLogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: str = Field(default="INFO", pattern=r"^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$")
    message: str = Field(min_length=1, max_length=4000)
    context: dict[str, JsonValue] = Field(default_factory=dict)
    event_time: datetime | None = None


class TaskLogBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entries: list[TaskLogEntry] = Field(min_length=1, max_length=100)
