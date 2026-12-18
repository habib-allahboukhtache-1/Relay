import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from relay.models.dependency import DependencyCondition, DependencyState
from relay.models.job_status import JobStatus


class JobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    task_type: str
    status: JobStatus
    priority: int
    dependency_condition: DependencyCondition
    dependency_state: DependencyState
    created_at: datetime


class DependencyAdd(BaseModel):
    model_config = ConfigDict(extra="forbid")

    depends_on_job_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    condition: DependencyCondition = DependencyCondition.ALL_SUCCESS


class DependencyList(BaseModel):
    job: JobSummary
    dependencies: list[JobSummary]


class DependentList(BaseModel):
    job: JobSummary
    dependents: list[JobSummary]


class DependencyGraphNode(BaseModel):
    id: uuid.UUID
    name: str
    status: JobStatus
    dependency_condition: DependencyCondition
    dependency_state: DependencyState


class DependencyGraphEdge(BaseModel):
    source: uuid.UUID
    target: uuid.UUID


class DependencyGraph(BaseModel):
    root_id: uuid.UUID
    nodes: list[DependencyGraphNode]
    edges: list[DependencyGraphEdge]
