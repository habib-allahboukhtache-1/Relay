import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from relay.api.api_auth import ApiGuard
from relay.api.deps import SessionDep
from relay.models.workflow import Workflow, WorkflowExecution, WorkflowVersion
from relay.schemas.workflows import (
    WorkflowAction,
    WorkflowCreate,
    WorkflowDefinition,
    WorkflowExecutionCreate,
    WorkflowExecutionDetail,
    WorkflowExecutionPage,
    WorkflowExecutionRead,
    WorkflowGraph,
    WorkflowPage,
    WorkflowRead,
    WorkflowStepExecutionRead,
    WorkflowUpdate,
    WorkflowVersionCreate,
    WorkflowVersionRead,
)
from relay.services.workflows import WorkflowService

router = APIRouter(prefix="/api/v1", tags=["workflows"])

LimitParam = Annotated[int, Query(ge=1, le=100)]
OffsetParam = Annotated[int, Query(ge=0)]


def _workflow_read(workflow: Workflow) -> WorkflowRead:
    return WorkflowRead.model_validate(workflow)


def _version_read(version: WorkflowVersion) -> WorkflowVersionRead:
    return WorkflowVersionRead(
        id=version.id,
        workflow_id=version.workflow_id,
        version=version.version,
        definition=WorkflowDefinition.model_validate(version.definition),
        created_at=version.created_at,
    )


def _execution_read(execution: WorkflowExecution) -> WorkflowExecutionRead:
    return WorkflowExecutionRead.model_validate(execution)


@router.post("/workflows", response_model=WorkflowRead, status_code=status.HTTP_201_CREATED)
async def create_workflow(
    body: WorkflowCreate, session: SessionDep, principal: ApiGuard
) -> WorkflowRead:
    return _workflow_read(
        await WorkflowService(session).create(body, owner_id=principal.owner_id)
    )


@router.post("/workflows/validate", response_model=WorkflowDefinition)
async def validate_workflow(
    body: WorkflowVersionCreate, session: SessionDep, principal: ApiGuard
) -> WorkflowDefinition:
    await WorkflowService(session).validate_definition(
        body.definition, owner_id=principal.owner_id
    )
    return body.definition


@router.get("/workflows", response_model=WorkflowPage)
async def list_workflows(
    session: SessionDep,
    principal: ApiGuard,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> WorkflowPage:
    items, total = await WorkflowService(session).list_workflows(
        limit=limit, offset=offset, owner_id=principal.owner_id
    )
    return WorkflowPage(
        items=[_workflow_read(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/workflows/{workflow_id}", response_model=WorkflowRead)
async def get_workflow(workflow_id: uuid.UUID, session: SessionDep, principal: ApiGuard) -> WorkflowRead:
    return _workflow_read(await WorkflowService(session).get(workflow_id, owner_id=principal.owner_id))


@router.patch("/workflows/{workflow_id}", response_model=WorkflowRead)
async def update_workflow(
    workflow_id: uuid.UUID, body: WorkflowUpdate, session: SessionDep, principal: ApiGuard
) -> WorkflowRead:
    return _workflow_read(
        await WorkflowService(session).update(workflow_id, body, owner_id=principal.owner_id)
    )


@router.post("/workflows/{workflow_id}/versions", response_model=WorkflowVersionRead)
async def create_workflow_version(
    workflow_id: uuid.UUID, body: WorkflowVersionCreate, session: SessionDep, principal: ApiGuard
) -> WorkflowVersionRead:
    return _version_read(
        await WorkflowService(session).create_version(workflow_id, body, owner_id=principal.owner_id)
    )


@router.get("/workflows/{workflow_id}/versions/{version}", response_model=WorkflowVersionRead)
async def get_workflow_version(
    workflow_id: uuid.UUID, version: int, session: SessionDep, principal: ApiGuard
) -> WorkflowVersionRead:
    return _version_read(
        await WorkflowService(session).get_version(workflow_id, version, owner_id=principal.owner_id)
    )


@router.post("/workflows/{workflow_id}/activate", response_model=WorkflowRead)
async def activate_workflow(
    workflow_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> WorkflowRead:
    return _workflow_read(await WorkflowService(session).activate(workflow_id, owner_id=principal.owner_id))


@router.post("/workflows/{workflow_id}/executions", response_model=WorkflowExecutionRead)
async def start_workflow_execution(
    workflow_id: uuid.UUID, body: WorkflowExecutionCreate, session: SessionDep, principal: ApiGuard
) -> WorkflowExecutionRead:
    return _execution_read(
        await WorkflowService(session).start_execution(
            workflow_id, body, owner_id=principal.owner_id
        )
    )


@router.get("/workflows/{workflow_id}/executions", response_model=WorkflowExecutionPage)
async def list_workflow_executions(
    workflow_id: uuid.UUID,
    session: SessionDep,
    principal: ApiGuard,
    limit: LimitParam = 20,
    offset: OffsetParam = 0,
) -> WorkflowExecutionPage:
    items, total = await WorkflowService(session).list_executions(
        workflow_id, limit=limit, offset=offset, owner_id=principal.owner_id
    )
    return WorkflowExecutionPage(
        items=[_execution_read(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/workflows/{workflow_id}/graph", response_model=WorkflowGraph)
async def get_workflow_graph(
    workflow_id: uuid.UUID,
    session: SessionDep,
    principal: ApiGuard,
    execution_id: Annotated[uuid.UUID | None, Query()] = None,
) -> WorkflowGraph:
    return await WorkflowService(session).graph(
        workflow_id, execution_id, owner_id=principal.owner_id
    )


@router.post("/workflows/{workflow_id}/pause", response_model=WorkflowExecutionRead)
async def pause_workflow(
    workflow_id: uuid.UUID,
    session: SessionDep,
    principal: ApiGuard,
    execution_id: Annotated[uuid.UUID | None, Query()] = None,
    body: WorkflowAction | None = None,
) -> WorkflowExecutionRead:
    return _execution_read(
        await WorkflowService(session).pause(
            workflow_id, execution_id, owner_id=principal.owner_id
        )
    )


@router.post("/workflows/{workflow_id}/resume", response_model=WorkflowExecutionRead)
async def resume_workflow(
    workflow_id: uuid.UUID,
    session: SessionDep,
    principal: ApiGuard,
    execution_id: Annotated[uuid.UUID | None, Query()] = None,
) -> WorkflowExecutionRead:
    return _execution_read(
        await WorkflowService(session).resume(
            workflow_id, execution_id, owner_id=principal.owner_id
        )
    )


@router.post("/workflows/{workflow_id}/cancel", response_model=WorkflowExecutionRead)
async def cancel_workflow(
    workflow_id: uuid.UUID,
    session: SessionDep,
    principal: ApiGuard,
    execution_id: Annotated[uuid.UUID | None, Query()] = None,
) -> WorkflowExecutionRead:
    return _execution_read(
        await WorkflowService(session).cancel(
            workflow_id, execution_id, owner_id=principal.owner_id
        )
    )


@router.get("/workflow-executions/{execution_id}", response_model=WorkflowExecutionDetail)
async def get_workflow_execution(
    execution_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> WorkflowExecutionDetail:
    execution, steps, definition = await WorkflowService(session).list_steps(
        execution_id, owner_id=principal.owner_id
    )
    return WorkflowExecutionDetail(
        execution=_execution_read(execution),
        definition=definition,
        steps=[WorkflowStepExecutionRead.model_validate(step) for step in steps],
    )


@router.get(
    "/workflow-executions/{execution_id}/steps",
    response_model=list[WorkflowStepExecutionRead],
)
async def list_workflow_steps(
    execution_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> list[WorkflowStepExecutionRead]:
    _, steps, _ = await WorkflowService(session).list_steps(
        execution_id, owner_id=principal.owner_id
    )
    return [WorkflowStepExecutionRead.model_validate(step) for step in steps]