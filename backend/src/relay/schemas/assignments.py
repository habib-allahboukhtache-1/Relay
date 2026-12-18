import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from relay.models.assignment_status import AssignmentStatus
from relay.schemas.common import Page
from relay.schemas.jobs import JobRead


class AssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    worker_id: uuid.UUID
    attempt_number: int
    status: AssignmentStatus
    claimed_at: datetime
    lease_expires_at: datetime
    deadline_at: datetime | None
    finished_at: datetime | None
    failure_reason: str | None
    error_category: str | None
    duration_ms: int | None
    execution_metadata: dict[str, JsonValue] | None
    result: JsonValue | None
    error: dict[str, JsonValue] | None
    created_at: datetime
    updated_at: datetime


class AssignmentPage(Page[AssignmentRead]):
    pass


class ClaimedJob(BaseModel):
    assignment_id: uuid.UUID
    fencing_token: uuid.UUID
    claimed_at: datetime
    lease_expires_at: datetime
    job: JobRead


class AssignmentComplete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fencing_token: uuid.UUID
    result: JsonValue = None
    execution_metadata: dict[str, JsonValue] | None = None


class AssignmentFailure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fencing_token: uuid.UUID
    code: str = Field(default="execution_failed", min_length=1, max_length=100)
    message: str = Field(default="Task execution failed.", min_length=1, max_length=2000)
    error_type: str | None = Field(default=None, max_length=200)
    retryable: bool = False
    timed_out: bool = False
    details: dict[str, JsonValue] | None = None
    execution_metadata: dict[str, JsonValue] | None = None


class AssignmentCancellation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fencing_token: uuid.UUID
    execution_metadata: dict[str, JsonValue] | None = None


class ReportedExecution(BaseModel):
    assignment: AssignmentRead
    job: JobRead
