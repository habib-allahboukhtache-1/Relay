import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from relay.api.api_auth import ApiGuard
from relay.api.deps import SessionDep
from relay.schemas.dependencies import (
    DependencyAdd,
    DependencyGraph,
    DependencyList,
    DependentList,
    JobSummary,
)
from relay.services.dependencies import DependencyService

router = APIRouter(prefix="/api/v1/jobs", tags=["dependencies"])


@router.post("/{job_id}/dependencies", response_model=DependencyList)
async def add_dependencies(
    job_id: uuid.UUID, body: DependencyAdd, session: SessionDep, principal: ApiGuard
) -> DependencyList:
    await DependencyService(session).add(
        job_id, body.depends_on_job_ids, body.condition, owner_id=principal.owner_id
    )
    job, dependencies = await DependencyService(session).list_dependencies(
        job_id, owner_id=principal.owner_id
    )
    return DependencyList(
        job=JobSummary.model_validate(job),
        dependencies=[JobSummary.model_validate(item) for item in dependencies],
    )


@router.get("/{job_id}/dependencies", response_model=DependencyList)
async def list_dependencies(
    job_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> DependencyList:
    job, dependencies = await DependencyService(session).list_dependencies(
        job_id, owner_id=principal.owner_id
    )
    return DependencyList(
        job=JobSummary.model_validate(job),
        dependencies=[JobSummary.model_validate(item) for item in dependencies],
    )


@router.get("/{job_id}/dependents", response_model=DependentList)
async def list_dependents(
    job_id: uuid.UUID, session: SessionDep, principal: ApiGuard
) -> DependentList:
    job, dependents = await DependencyService(session).list_dependents(
        job_id, owner_id=principal.owner_id
    )
    return DependentList(
        job=JobSummary.model_validate(job),
        dependents=[JobSummary.model_validate(item) for item in dependents],
    )


@router.get("/{job_id}/dependency-graph", response_model=DependencyGraph)
async def dependency_graph(
    job_id: uuid.UUID,
    session: SessionDep,
    principal: ApiGuard,
    depth: Annotated[int, Query(ge=1, le=10)] = 3,
) -> DependencyGraph:
    return await DependencyService(session).graph(
        job_id, depth=depth, owner_id=principal.owner_id
    )