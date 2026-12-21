import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.assignment import JobAssignment
from relay.models.assignment_status import AssignmentStatus
from relay.models.dead_letter import DeadLetterEntry
from relay.models.dependency import DependencyCondition, DependencyState, JobDependency
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.schemas.dependencies import (
    DependencyGraph,
    DependencyGraphEdge,
    DependencyGraphNode,
)
from relay.services.clock import database_now
from relay.services.errors import (
    DependencyCycleError,
    JobNotEligibleForDependenciesError,
    NotFoundError,
)
from relay.services.state import apply_transition

MAX_GRAPH_NODES = 200


class DependencyService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(
        self,
        job_id: uuid.UUID,
        dependency_ids: list[uuid.UUID],
        condition: DependencyCondition,
        *,
        owner_id: uuid.UUID | None = None,
    ) -> Job:
        job = await self._lock(job_id, owner_id=owner_id)
        if job.status not in {JobStatus.PENDING, JobStatus.QUEUED} or job.attempt_count > 0:
            raise JobNotEligibleForDependenciesError(
                "Dependencies can only be attached before a job is claimed."
            )
        active = await self.session.scalar(
            select(func.count())
            .select_from(JobAssignment)
            .where(
                JobAssignment.job_id == job.id,
                JobAssignment.status == AssignmentStatus.ACTIVE,
            )
        )
        if active:
            raise JobNotEligibleForDependenciesError("The job already has an active assignment.")

        unique_ids = sorted(set(dependency_ids), key=str)
        if job.id in unique_ids:
            raise DependencyCycleError("A job cannot depend on itself.")
        prerequisite_statement = select(Job).where(Job.id.in_(unique_ids))
        if owner_id is not None:
            prerequisite_statement = prerequisite_statement.where(Job.owner_id == owner_id)
        prerequisites = list((await self.session.scalars(prerequisite_statement)).all())
        if len(prerequisites) != len(unique_ids):
            raise NotFoundError("One or more dependency jobs were not found.")
        for prerequisite in prerequisites:
            if await self._reachable(prerequisite.id, job.id):
                raise DependencyCycleError("The dependency would create a cycle.")

        now = await database_now(self.session)
        if job.status is JobStatus.QUEUED:
            apply_transition(job, JobStatus.PENDING, at=now)
        job.dependency_condition = condition
        job.dependency_state = DependencyState.WAITING
        job.updated_at = now

        await self.session.execute(
            insert(JobDependency)
            .values(
                [
                    {"job_id": job.id, "depends_on_job_id": prerequisite_id}
                    for prerequisite_id in unique_ids
                ]
            )
            .on_conflict_do_nothing()
        )
        await self._evaluate(job, now)
        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def list_dependencies(
        self, job_id: uuid.UUID, *, owner_id: uuid.UUID | None = None
    ) -> tuple[Job, list[Job]]:
        job = await self._get(job_id, owner_id=owner_id)
        dependencies = list(
            (
                await self.session.scalars(
                    select(Job)
                    .join(JobDependency, JobDependency.depends_on_job_id == Job.id)
                    .where(JobDependency.job_id == job_id)
                    .order_by(Job.created_at.asc(), Job.id.asc())
                )
            ).all()
        )
        return job, dependencies

    async def list_dependents(
        self, job_id: uuid.UUID, *, owner_id: uuid.UUID | None = None
    ) -> tuple[Job, list[Job]]:
        job = await self._get(job_id, owner_id=owner_id)
        dependents = list(
            (
                await self.session.scalars(
                    select(Job)
                    .join(JobDependency, JobDependency.job_id == Job.id)
                    .where(JobDependency.depends_on_job_id == job_id)
                    .order_by(Job.created_at.asc(), Job.id.asc())
                )
            ).all()
        )
        return job, dependents

    async def graph(
        self, job_id: uuid.UUID, *, depth: int = 3, owner_id: uuid.UUID | None = None
    ) -> DependencyGraph:
        await self._get(job_id, owner_id=owner_id)
        nodes: set[uuid.UUID] = {job_id}
        edges: set[tuple[uuid.UUID, uuid.UUID]] = set()
        frontier = {job_id}

        for _ in range(depth):
            if not frontier or len(nodes) >= MAX_GRAPH_NODES:
                break
            parents = (
                await self.session.execute(
                    select(JobDependency.job_id, JobDependency.depends_on_job_id).where(
                        JobDependency.job_id.in_(frontier)
                    )
                )
            ).all()
            children = (
                await self.session.execute(
                    select(JobDependency.job_id, JobDependency.depends_on_job_id).where(
                        JobDependency.depends_on_job_id.in_(frontier)
                    )
                )
            ).all()
            next_frontier: set[uuid.UUID] = set()
            for dependent, prerequisite in [*parents, *children]:
                edges.add((prerequisite, dependent))
                for candidate in (dependent, prerequisite):
                    if candidate not in nodes and len(nodes) < MAX_GRAPH_NODES:
                        nodes.add(candidate)
                        next_frontier.add(candidate)
            frontier = next_frontier

        jobs = {
            job.id: job
            for job in (await self.session.scalars(select(Job).where(Job.id.in_(nodes)))).all()
        }
        return DependencyGraph(
            root_id=job_id,
            nodes=[
                DependencyGraphNode(
                    id=item.id,
                    name=item.name,
                    status=item.status,
                    dependency_condition=item.dependency_condition,
                    dependency_state=item.dependency_state,
                )
                for item in sorted(jobs.values(), key=lambda value: str(value.id))
            ],
            edges=[
                DependencyGraphEdge(source=source, target=target)
                for source, target in sorted(edges, key=lambda edge: (str(edge[0]), str(edge[1])))
                if source in jobs and target in jobs
            ],
        )

    async def resolve_dependents(self, prerequisite_job_id: uuid.UUID, *, now: datetime) -> int:
        dependent_ids = list(
            (
                await self.session.scalars(
                    select(JobDependency.job_id)
                    .where(JobDependency.depends_on_job_id == prerequisite_job_id)
                    .distinct()
                    .order_by(JobDependency.job_id)
                )
            ).all()
        )
        resolved = 0
        for dependent_id in dependent_ids:
            dependent = await self.session.scalar(
                select(Job).where(Job.id == dependent_id).with_for_update()
            )
            if dependent is None or dependent.dependency_state is not DependencyState.WAITING:
                continue
            await self._evaluate(dependent, now)
            resolved += 1
        return resolved

    async def _evaluate(self, job: Job, now: datetime) -> None:
        if job.dependency_state is not DependencyState.WAITING:
            return
        dependency_ids = list(
            (
                await self.session.scalars(
                    select(JobDependency.depends_on_job_id).where(JobDependency.job_id == job.id)
                )
            ).all()
        )
        if not dependency_ids:
            job.dependency_state = DependencyState.SATISFIED
            return
        dependencies = list(
            (await self.session.scalars(select(Job).where(Job.id.in_(dependency_ids)))).all()
        )
        terminal = [item for item in dependencies if item.status.is_terminal]
        successes = [item for item in terminal if item.status is JobStatus.COMPLETED]

        satisfied = False
        failed = False
        if job.dependency_condition is DependencyCondition.ALL_SUCCESS:
            failed = any(item.status is not JobStatus.COMPLETED for item in terminal)
            satisfied = len(successes) == len(dependencies)
        elif job.dependency_condition is DependencyCondition.ALL_COMPLETED:
            satisfied = len(terminal) == len(dependencies)
        else:  # ANY_SUCCESS
            satisfied = bool(successes)
            failed = len(terminal) == len(dependencies) and not successes

        if failed:
            job.dependency_state = DependencyState.FAILED
            job.failure_reason = "dependency_failed"
            job.error = {
                "code": "dependency_failed",
                "message": "A required dependency did not complete successfully.",
                "dependencies": [
                    {"job_id": str(item.id), "status": item.status.value} for item in terminal
                ],
            }
            if job.status is JobStatus.QUEUED:
                apply_transition(job, JobStatus.PENDING, at=now)
            apply_transition(job, JobStatus.FAILED, at=now)
            self.session.add(
                DeadLetterEntry(
                    job_id=job.id,
                    reason="dependency_failed",
                    final_failure_reason="dependency_failed",
                    error_category="PERMANENT",
                    dead_lettered_at=now,
                )
            )
        elif satisfied:
            job.dependency_state = DependencyState.SATISFIED
            if job.status is JobStatus.PENDING and (
                job.scheduled_at is None or job.scheduled_at <= now
            ):
                apply_transition(job, JobStatus.QUEUED, at=now)

    async def _reachable(self, start: uuid.UUID, target: uuid.UUID) -> bool:
        frontier = {start}
        seen: set[uuid.UUID] = set()
        while frontier and len(seen) < MAX_GRAPH_NODES:
            next_ids = (
                set(
                    (
                        await self.session.scalars(
                            select(JobDependency.depends_on_job_id).where(
                                JobDependency.job_id.in_(frontier)
                            )
                        )
                    ).all()
                )
                - seen
            )
            if target in next_ids:
                return True
            seen |= next_ids
            frontier = next_ids
        return False

    async def _lock(self, job_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Job:
        job = await self.session.scalar(select(Job).where(Job.id == job_id).with_for_update())
        if job is None or (owner_id is not None and job.owner_id != owner_id):
            raise NotFoundError(f"Job {job_id} was not found.")
        return job

    async def _get(self, job_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Job:
        job = await self.session.get(Job, job_id)
        if job is None or (owner_id is not None and job.owner_id != owner_id):
            raise NotFoundError(f"Job {job_id} was not found.")
        return job
