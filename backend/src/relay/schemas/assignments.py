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
    finished_at: datetime | None
    execution_metadata: dict[str, JsonValue] | None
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
    error: dict[str, JsonValue] | None = None
    failure_reason: str = Field(default="execution_failed", min_length=1, max_length=64)
    execution_metadata: dict[str, JsonValue] | None = None


class ReportedExecution(BaseModel):
    assignment: AssignmentRead
    job: JobRead
