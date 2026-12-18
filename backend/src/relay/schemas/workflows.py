import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from relay.domain.retry import RetryPolicy
from relay.models.workflow import (
    FailureStrategy,
    StepExecutionStatus,
    WorkflowExecutionStatus,
    WorkflowStatus,
)
from relay.schemas.common import Page


class StepOutputRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step: str = Field(min_length=1, max_length=100)
    path: list[str | int] = Field(default_factory=list)


class WorkflowCondition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["step_status", "step_output", "all", "any", "not"]
    step: str | None = None
    statuses: list[StepExecutionStatus] | None = None
    path: list[str | int] = Field(default_factory=list)
    operator: Literal["equals", "not_equals", "exists", "in"] | None = None
    value: JsonValue = None
    conditions: list["WorkflowCondition"] = Field(default_factory=list)

    @model_validator(mode="after")
    def shape_matches_kind(self) -> "WorkflowCondition":
        if self.kind == "step_status":
            if self.step is None or not self.statuses:
                raise ValueError("step_status requires step and statuses.")
        elif self.kind == "step_output":
            if self.step is None or self.operator is None:
                raise ValueError("step_output requires step and operator.")
            if self.operator in {"equals", "not_equals", "in"} and self.value is None:
                raise ValueError(f"{self.operator} requires a value.")
        elif self.kind in {"all", "any"}:
            if not self.conditions:
                raise ValueError(f"{self.kind} requires at least one condition.")
        elif self.kind == "not" and len(self.conditions) != 1:
            raise ValueError("not requires exactly one condition.")
        return self

    def referenced_steps(self) -> set[str]:
        steps: set[str] = set()
        if self.step is not None:
            steps.add(self.step)
        for child in self.conditions:
            steps.update(child.referenced_steps())
        return steps


class WorkflowStepDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=100, pattern=r"^[a-z][a-z0-9_-]*$")
    name: str = Field(min_length=1, max_length=150)
    task_type: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    queue_id: uuid.UUID
    payload: JsonValue = Field(default_factory=dict)
    input_from: dict[str, StepOutputRef] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)
    condition: WorkflowCondition | None = None
    timeout_seconds: int | None = Field(default=None, ge=1, le=86_400)
    retry_policy: RetryPolicy | None = None
    optional: bool = False


class WorkflowDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    failure_strategy: FailureStrategy = FailureStrategy.FAIL_FAST
    metadata: dict[str, JsonValue] | None = None
    steps: list[WorkflowStepDefinition] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def graph_is_valid(self) -> "WorkflowDefinition":
        ids = [step.id for step in self.steps]
        if len(ids) != len(set(ids)):
            raise ValueError("Step identifiers must be unique.")

        known = set(ids)
        graph: dict[str, set[str]] = {}
        for step in self.steps:
            if len(step.depends_on) != len(set(step.depends_on)):
                raise ValueError(f"Step '{step.id}' has duplicate dependencies.")
            unknown = set(step.depends_on) - known
            if unknown:
                raise ValueError(f"Step '{step.id}' depends on unknown steps: {sorted(unknown)}")
            if step.id in step.depends_on:
                raise ValueError(f"Step '{step.id}' cannot depend on itself.")
            graph[step.id] = set(step.depends_on)

            referenced: set[str] = set()
            if step.condition is not None:
                referenced.update(step.condition.referenced_steps())
            for reference in step.input_from.values():
                referenced.add(reference.step)
            unrelated = referenced - set(step.depends_on)
            if unrelated:
                raise ValueError(
                    f"Step '{step.id}' references steps it does not depend on: {sorted(unrelated)}"
                )

        indegree = {step_id: len(dependencies) for step_id, dependencies in graph.items()}
        ready = [step_id for step_id, degree in indegree.items() if degree == 0]
        visited = 0
        while ready:
            current = ready.pop()
            visited += 1
            for candidate, dependencies in graph.items():
                if current in dependencies:
                    indegree[candidate] -= 1
                    if indegree[candidate] == 0:
                        ready.append(candidate)
        if visited != len(graph):
            raise ValueError("Workflow steps contain a dependency cycle.")
        return self


class WorkflowCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    definition: WorkflowDefinition
    metadata: dict[str, JsonValue] | None = None


class WorkflowUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    metadata: dict[str, JsonValue] | None = None


class WorkflowVersionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    definition: WorkflowDefinition


class WorkflowRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    status: WorkflowStatus
    failure_strategy: FailureStrategy
    metadata: dict[str, JsonValue] | None = Field(
        default=None, validation_alias="workflow_metadata"
    )
    latest_version: int
    activated_at: datetime | None
    created_at: datetime
    updated_at: datetime


class WorkflowPage(Page[WorkflowRead]):
    pass


class WorkflowVersionRead(BaseModel):
    id: uuid.UUID
    workflow_id: uuid.UUID
    version: int
    definition: WorkflowDefinition
    created_at: datetime


class WorkflowExecutionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int | None = Field(default=None, ge=1)
    parameters: dict[str, JsonValue] = Field(default_factory=dict)


class WorkflowExecutionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workflow_id: uuid.UUID
    workflow_version_id: uuid.UUID
    version_number: int
    status: WorkflowExecutionStatus
    failure_strategy: FailureStrategy
    parameters: dict[str, JsonValue]
    started_at: datetime | None
    completed_at: datetime | None
    paused_at: datetime | None
    cancelled_at: datetime | None
    failure_reason: str | None
    error: dict[str, JsonValue] | None
    created_at: datetime
    updated_at: datetime


class WorkflowExecutionPage(Page[WorkflowExecutionRead]):
    pass


class WorkflowStepExecutionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workflow_execution_id: uuid.UUID
    step_id: str
    name: str
    task_type: str
    status: StepExecutionStatus
    optional: bool
    job_id: uuid.UUID | None
    condition_result: bool | None
    output: JsonValue | None
    error: dict[str, JsonValue] | None
    scheduled_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class WorkflowExecutionDetail(BaseModel):
    execution: WorkflowExecutionRead
    definition: WorkflowDefinition
    steps: list[WorkflowStepExecutionRead]


class WorkflowGraphNode(BaseModel):
    id: str
    name: str
    task_type: str
    status: StepExecutionStatus | None = None


class WorkflowGraphEdge(BaseModel):
    source: str
    target: str


class WorkflowGraph(BaseModel):
    workflow_id: uuid.UUID
    version: int
    nodes: list[WorkflowGraphNode]
    edges: list[WorkflowGraphEdge]


class WorkflowAction(BaseModel):
    reason: str | None = Field(default=None, max_length=255)
