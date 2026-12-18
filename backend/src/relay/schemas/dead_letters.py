import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from relay.schemas.assignments import AssignmentRead
from relay.schemas.common import Page
from relay.schemas.jobs import JobRead


class DeadLetterRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    reason: str
    final_failure_reason: str | None
    error_category: str | None
    dead_lettered_at: datetime
    requeued_job_id: uuid.UUID | None
    requeued_at: datetime | None
    discarded_at: datetime | None
    discard_reason: str | None
    created_at: datetime
    updated_at: datetime


class DeadLetterPage(Page[DeadLetterRead]):
    pass


class DeadLetterDetail(BaseModel):
    entry: DeadLetterRead
    job: JobRead
    attempts: list[AssignmentRead]


class DeadLetterRequeueResult(BaseModel):
    entry: DeadLetterRead
    job: JobRead


class DeadLetterDiscard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: bool = False
    reason: str | None = Field(default=None, max_length=255)
