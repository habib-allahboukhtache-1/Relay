from collections.abc import Mapping
from types import MappingProxyType

from relay.models.workflow import (
    WorkflowExecutionStatus,
    WorkflowStatus,
)

ALLOWED_WORKFLOW_TRANSITIONS: Mapping[WorkflowStatus, frozenset[WorkflowStatus]] = MappingProxyType(
    {
        WorkflowStatus.DRAFT: frozenset({WorkflowStatus.ACTIVE}),
        WorkflowStatus.ACTIVE: frozenset({WorkflowStatus.RUNNING, WorkflowStatus.DRAFT}),
        WorkflowStatus.RUNNING: frozenset(
            {
                WorkflowStatus.PAUSED,
                WorkflowStatus.COMPLETED,
                WorkflowStatus.FAILED,
                WorkflowStatus.CANCELLED,
            }
        ),
        WorkflowStatus.PAUSED: frozenset({WorkflowStatus.RUNNING, WorkflowStatus.CANCELLED}),
        WorkflowStatus.COMPLETED: frozenset({WorkflowStatus.ACTIVE, WorkflowStatus.RUNNING}),
        WorkflowStatus.FAILED: frozenset({WorkflowStatus.ACTIVE, WorkflowStatus.RUNNING}),
        WorkflowStatus.CANCELLED: frozenset({WorkflowStatus.ACTIVE}),
    }
)

ALLOWED_EXECUTION_TRANSITIONS: Mapping[
    WorkflowExecutionStatus, frozenset[WorkflowExecutionStatus]
] = MappingProxyType(
    {
        WorkflowExecutionStatus.RUNNING: frozenset(
            {
                WorkflowExecutionStatus.PAUSED,
                WorkflowExecutionStatus.COMPLETED,
                WorkflowExecutionStatus.FAILED,
                WorkflowExecutionStatus.CANCELLED,
            }
        ),
        WorkflowExecutionStatus.PAUSED: frozenset(
            {
                WorkflowExecutionStatus.RUNNING,
                WorkflowExecutionStatus.CANCELLED,
            }
        ),
        WorkflowExecutionStatus.COMPLETED: frozenset(),
        WorkflowExecutionStatus.FAILED: frozenset(),
        WorkflowExecutionStatus.CANCELLED: frozenset(),
    }
)


def can_transition_workflow(source: WorkflowStatus, target: WorkflowStatus) -> bool:
    return target in ALLOWED_WORKFLOW_TRANSITIONS[source]


def can_transition_execution(
    source: WorkflowExecutionStatus, target: WorkflowExecutionStatus
) -> bool:
    return target in ALLOWED_EXECUTION_TRANSITIONS[source]
