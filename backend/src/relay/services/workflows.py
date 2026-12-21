import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.queue import Queue
from relay.models.workflow import (
    FailureStrategy,
    StepExecutionStatus,
    Workflow,
    WorkflowExecution,
    WorkflowExecutionStatus,
    WorkflowStatus,
    WorkflowStepExecution,
    WorkflowVersion,
)
from relay.observability.metrics import record_workflow_execution
from relay.schemas.jobs import JobCreate
from relay.schemas.workflows import (
    WorkflowCondition,
    WorkflowCreate,
    WorkflowDefinition,
    WorkflowExecutionCreate,
    WorkflowGraph,
    WorkflowGraphEdge,
    WorkflowGraphNode,
    WorkflowStepDefinition,
    WorkflowUpdate,
    WorkflowVersionCreate,
)
from relay.services.clock import database_now
from relay.services.errors import ConflictError, NotFoundError
from relay.services.jobs import build_job
from relay.services.state import apply_transition
from relay.services.webhooks import emit_webhook
from relay.services.workflow_state import (
    can_transition_workflow,
)

_TERMINAL_STEP = {
    StepExecutionStatus.COMPLETED,
    StepExecutionStatus.FAILED,
    StepExecutionStatus.SKIPPED,
    StepExecutionStatus.CANCELLED,
}


class WorkflowService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def validate_definition(
        self, definition: WorkflowDefinition, *, owner_id: uuid.UUID | None = None
    ) -> None:
        queue_ids = {step.queue_id for step in definition.steps}
        statement = select(Queue.id).where(Queue.id.in_(queue_ids))
        if owner_id is not None:
            statement = statement.where(Queue.owner_id == owner_id)
        found = set((await self.session.scalars(statement)).all())
        missing = queue_ids - found
        if missing:
            raise NotFoundError(f"Queues not found: {', '.join(str(item) for item in missing)}")

    async def create(
        self, data: WorkflowCreate, *, owner_id: uuid.UUID | None = None
    ) -> Workflow:
        definition = data.definition
        await self.validate_definition(definition, owner_id=owner_id)
        workflow = Workflow(
            owner_id=owner_id,
            name=definition.name,
            description=definition.description,
            status=WorkflowStatus.DRAFT,
            failure_strategy=definition.failure_strategy,
            workflow_metadata=data.metadata or definition.metadata,
            latest_version=1,
        )
        self.session.add(workflow)
        await self.session.flush()
        self.session.add(
            WorkflowVersion(
                workflow_id=workflow.id,
                version=1,
                definition=definition.model_dump(mode="json"),
            )
        )
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("A workflow with that name already exists.") from exc
        await self.session.refresh(workflow)
        return workflow

    async def get(self, workflow_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Workflow:
        workflow = await self.session.get(Workflow, workflow_id)
        if workflow is None or (owner_id is not None and workflow.owner_id != owner_id):
            raise NotFoundError(f"Workflow {workflow_id} was not found.")
        return workflow

    async def list_workflows(
        self,
        *,
        status: WorkflowStatus | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[Workflow], int]:
        conditions = []
        if owner_id is not None:
            conditions.append(Workflow.owner_id == owner_id)
        if status is not None:
            conditions.append(Workflow.status == status)
        if search:
            conditions.append(Workflow.name.ilike(f"%{search}%"))
        total = await self.session.scalar(
            select(func.count()).select_from(Workflow).where(*conditions)
        )
        items = list(
            (
                await self.session.scalars(
                    select(Workflow)
                    .where(*conditions)
                    .order_by(Workflow.name.asc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0

    async def update(
        self, workflow_id: uuid.UUID, data: WorkflowUpdate, *, owner_id: uuid.UUID | None = None
    ) -> Workflow:
        workflow = await self._lock_workflow(workflow_id, owner_id=owner_id)
        changes = data.model_dump(exclude_unset=True)
        if "metadata" in changes:
            workflow.workflow_metadata = changes.pop("metadata")
        for field, value in changes.items():
            setattr(workflow, field, value)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("A workflow with that name already exists.") from exc
        await self.session.refresh(workflow)
        return workflow

    async def create_version(
        self, workflow_id: uuid.UUID, data: WorkflowVersionCreate, *, owner_id: uuid.UUID | None = None
    ) -> WorkflowVersion:
        workflow = await self._lock_workflow(workflow_id, owner_id=owner_id)
        await self.validate_definition(data.definition, owner_id=owner_id)
        version = WorkflowVersion(
            workflow_id=workflow.id,
            version=workflow.latest_version + 1,
            definition=data.definition.model_dump(mode="json"),
        )
        workflow.latest_version = version.version
        workflow.failure_strategy = data.definition.failure_strategy
        self.session.add(version)
        await self.session.commit()
        await self.session.refresh(version)
        return version

    async def get_version(
        self, workflow_id: uuid.UUID, version: int | None = None, *, owner_id: uuid.UUID | None = None
    ) -> WorkflowVersion:
        workflow = await self.get(workflow_id, owner_id=owner_id)
        number = version or workflow.latest_version
        found = await self.session.scalar(
            select(WorkflowVersion).where(
                WorkflowVersion.workflow_id == workflow_id,
                WorkflowVersion.version == number,
            )
        )
        if found is None:
            raise NotFoundError(f"Workflow version {number} was not found.")
        return found

    async def activate(self, workflow_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> Workflow:
        workflow = await self._lock_workflow(workflow_id, owner_id=owner_id)
        if not can_transition_workflow(workflow.status, WorkflowStatus.ACTIVE):
            raise ConflictError(f"Workflow cannot be activated from {workflow.status.value}.")
        await self.validate_definition(
            WorkflowDefinition.model_validate((await self.get_version(workflow.id)).definition),
            owner_id=owner_id,
        )
        workflow.status = WorkflowStatus.ACTIVE
        workflow.activated_at = await database_now(self.session)
        await self.session.commit()
        await self.session.refresh(workflow)
        return workflow

    async def start_execution(
        self, workflow_id: uuid.UUID, data: WorkflowExecutionCreate, *, owner_id: uuid.UUID | None = None
    ) -> WorkflowExecution:
        workflow = await self._lock_workflow(workflow_id, owner_id=owner_id)
        if workflow.status is not WorkflowStatus.ACTIVE:
            raise ConflictError(
                f"Workflow must be ACTIVE to start an execution, not {workflow.status.value}."
            )
        version = await self.get_version(workflow.id, data.version, owner_id=owner_id)
        definition = WorkflowDefinition.model_validate(version.definition)
        now = await database_now(self.session)
        execution = WorkflowExecution(
            workflow_id=workflow.id,
            workflow_version_id=version.id,
            version_number=version.version,
            status=WorkflowExecutionStatus.RUNNING,
            failure_strategy=definition.failure_strategy,
            parameters=data.parameters,
            started_at=now,
        )
        self.session.add(execution)
        await self.session.flush()
        for step in definition.steps:
            self.session.add(
                WorkflowStepExecution(
                    workflow_execution_id=execution.id,
                    step_id=step.id,
                    name=step.name,
                    task_type=step.task_type,
                    status=StepExecutionStatus.PENDING,
                    optional=step.optional,
                )
            )
        workflow.status = WorkflowStatus.RUNNING
        await self.session.flush()
        await WorkflowOrchestrator(self.session).schedule_ready(execution, definition, now)
        await emit_webhook(
            self.session,
            "workflow.started",
            {
                "workflow_id": str(workflow.id),
                "execution_id": str(execution.id),
                "version": version.version,
            },
            owner_id=workflow.owner_id,
        )
        await self.session.commit()
        await self.session.refresh(execution)
        return execution

    async def pause(
        self, workflow_id: uuid.UUID, execution_id: uuid.UUID | None = None, *, owner_id: uuid.UUID | None = None
    ) -> WorkflowExecution:
        execution = await self._lock_execution(workflow_id, execution_id, owner_id=owner_id)
        if execution.status is not WorkflowExecutionStatus.RUNNING:
            raise ConflictError("Only a running execution can be paused.")
        now = await database_now(self.session)
        execution.status = WorkflowExecutionStatus.PAUSED
        execution.paused_at = now
        workflow = await self._lock_workflow(workflow_id)
        if can_transition_workflow(workflow.status, WorkflowStatus.PAUSED):
            workflow.status = WorkflowStatus.PAUSED
        await self.session.commit()
        await self.session.refresh(execution)
        return execution

    async def resume(
        self, workflow_id: uuid.UUID, execution_id: uuid.UUID | None = None, *, owner_id: uuid.UUID | None = None
    ) -> WorkflowExecution:
        execution = await self._lock_execution(workflow_id, execution_id, owner_id=owner_id)
        if execution.status is not WorkflowExecutionStatus.PAUSED:
            raise ConflictError("Only a paused execution can be resumed.")
        now = await database_now(self.session)
        execution.status = WorkflowExecutionStatus.RUNNING
        execution.paused_at = None
        workflow = await self._lock_workflow(workflow_id)
        if can_transition_workflow(workflow.status, WorkflowStatus.RUNNING):
            workflow.status = WorkflowStatus.RUNNING
        version = await self.session.get(WorkflowVersion, execution.workflow_version_id)
        assert version is not None
        await WorkflowOrchestrator(self.session).schedule_ready(
            execution, WorkflowDefinition.model_validate(version.definition), now
        )
        await self.session.commit()
        await self.session.refresh(execution)
        return execution

    async def cancel(
        self, workflow_id: uuid.UUID, execution_id: uuid.UUID | None = None, *, owner_id: uuid.UUID | None = None
    ) -> WorkflowExecution:
        execution = await self._lock_execution(workflow_id, execution_id, owner_id=owner_id)
        if execution.status.is_terminal:
            return execution
        now = await database_now(self.session)
        execution.status = WorkflowExecutionStatus.CANCELLED
        execution.cancelled_at = now
        execution.completed_at = now
        workflow = await self._lock_workflow(workflow_id)
        if can_transition_workflow(workflow.status, WorkflowStatus.CANCELLED):
            workflow.status = WorkflowStatus.CANCELLED
        steps = list(
            (
                await self.session.scalars(
                    select(WorkflowStepExecution).where(
                        WorkflowStepExecution.workflow_execution_id == execution.id
                    )
                )
            ).all()
        )
        job_ids = []
        for step in steps:
            if step.status is StepExecutionStatus.PENDING:
                step.status = StepExecutionStatus.CANCELLED
                step.completed_at = now
            elif step.job_id is not None and step.status not in _TERMINAL_STEP:
                job_ids.append(step.job_id)
        await emit_webhook(
            self.session,
            "workflow.cancelled",
            {
                "workflow_id": str(workflow_id),
                "execution_id": str(execution.id),
            },
            owner_id=workflow.owner_id,
        )
        await self.session.commit()

        # Job cancellation is a separate, cooperative concern. It is best-effort
        # and cannot force arbitrary handler code to stop.
        from relay.services.jobs import JobService

        for job_id in job_ids:
            try:
                await JobService(self.session).cancel(job_id)
            except ConflictError:
                await self.session.rollback()
        await self.session.refresh(execution)
        return execution

    async def get_execution(
        self, execution_id: uuid.UUID, *, owner_id: uuid.UUID | None = None
    ) -> WorkflowExecution:
        execution = await self.session.get(WorkflowExecution, execution_id)
        if execution is None:
            raise NotFoundError(f"Workflow execution {execution_id} was not found.")
        if owner_id is not None:
            workflow = await self.session.get(Workflow, execution.workflow_id)
            if workflow is None or workflow.owner_id != owner_id:
                raise NotFoundError(f"Workflow execution {execution_id} was not found.")
        return execution

    async def list_executions(
        self,
        workflow_id: uuid.UUID,
        *,
        status: WorkflowExecutionStatus | None = None,
        limit: int = 20,
        offset: int = 0,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[WorkflowExecution], int]:
        await self.get(workflow_id, owner_id=owner_id)
        conditions = [WorkflowExecution.workflow_id == workflow_id]
        if status is not None:
            conditions.append(WorkflowExecution.status == status)
        total = await self.session.scalar(
            select(func.count()).select_from(WorkflowExecution).where(*conditions)
        )
        items = list(
            (
                await self.session.scalars(
                    select(WorkflowExecution)
                    .where(*conditions)
                    .order_by(WorkflowExecution.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0

    async def list_steps(
        self, execution_id: uuid.UUID, *, owner_id: uuid.UUID | None = None
    ) -> tuple[WorkflowExecution, list[WorkflowStepExecution], WorkflowDefinition]:
        execution = await self.get_execution(execution_id, owner_id=owner_id)
        version = await self.session.get(WorkflowVersion, execution.workflow_version_id)
        assert version is not None
        steps = list(
            (
                await self.session.scalars(
                    select(WorkflowStepExecution)
                    .where(WorkflowStepExecution.workflow_execution_id == execution.id)
                    .order_by(
                        WorkflowStepExecution.created_at.asc(), WorkflowStepExecution.step_id.asc()
                    )
                )
            ).all()
        )
        return execution, steps, WorkflowDefinition.model_validate(version.definition)

    async def graph(
        self, workflow_id: uuid.UUID, execution_id: uuid.UUID | None = None, *, owner_id: uuid.UUID | None = None
    ) -> WorkflowGraph:
        workflow = await self.get(workflow_id, owner_id=owner_id)
        version = await self.get_version(workflow.id, owner_id=owner_id)
        definition = WorkflowDefinition.model_validate(version.definition)
        statuses: dict[str, StepExecutionStatus] = {}
        if execution_id is not None:
            _, steps, _ = await self.list_steps(execution_id, owner_id=owner_id)
            statuses = {step.step_id: step.status for step in steps}
        return WorkflowGraph(
            workflow_id=workflow.id,
            version=version.version,
            nodes=[
                WorkflowGraphNode(
                    id=step.id,
                    name=step.name,
                    task_type=step.task_type,
                    status=statuses.get(step.id),
                )
                for step in definition.steps
            ],
            edges=[
                WorkflowGraphEdge(source=dependency, target=step.id)
                for step in definition.steps
                for dependency in step.depends_on
            ],
        )

    async def _lock_workflow(
        self, workflow_id: uuid.UUID, *, owner_id: uuid.UUID | None = None
    ) -> Workflow:
        workflow = await self.session.scalar(
            select(Workflow).where(Workflow.id == workflow_id).with_for_update()
        )
        if workflow is None or (owner_id is not None and workflow.owner_id != owner_id):
            raise NotFoundError(f"Workflow {workflow_id} was not found.")
        return workflow

    async def _lock_execution(
        self,
        workflow_id: uuid.UUID,
        execution_id: uuid.UUID | None,
        *,
        owner_id: uuid.UUID | None = None,
    ) -> WorkflowExecution:
        await self._lock_workflow(workflow_id, owner_id=owner_id)
        statement = select(WorkflowExecution).where(WorkflowExecution.workflow_id == workflow_id)
        if execution_id is not None:
            statement = statement.where(WorkflowExecution.id == execution_id)
        else:
            statement = (
                statement.where(
                    WorkflowExecution.status.in_(
                        [WorkflowExecutionStatus.RUNNING, WorkflowExecutionStatus.PAUSED]
                    )
                )
                .order_by(WorkflowExecution.created_at.desc())
                .limit(1)
            )
        execution = await self.session.scalar(statement.with_for_update())
        if execution is None:
            raise NotFoundError("No matching workflow execution was found.")
        return execution


class WorkflowOrchestrator:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def on_job_terminal(self, job: Job, *, now: datetime) -> None:
        step_ref = await self.session.scalar(
            select(WorkflowStepExecution.id).where(WorkflowStepExecution.job_id == job.id)
        )
        if step_ref is None:
            return
        step_ref_row = await self.session.get(WorkflowStepExecution, step_ref)
        assert step_ref_row is not None
        execution = await self.session.scalar(
            select(WorkflowExecution)
            .where(WorkflowExecution.id == step_ref_row.workflow_execution_id)
            .with_for_update()
        )
        if execution is None:
            return
        step = await self.session.scalar(
            select(WorkflowStepExecution)
            .where(WorkflowStepExecution.id == step_ref)
            .with_for_update()
        )
        if step is None:
            return
        self._sync_step(step, job, now)
        if execution.status is WorkflowExecutionStatus.RUNNING:
            version = await self.session.get(WorkflowVersion, execution.workflow_version_id)
            assert version is not None
            definition = WorkflowDefinition.model_validate(version.definition)
            await self.schedule_ready(execution, definition, now)
            await self._finalize(execution, now)

    async def reconcile(self, *, limit: int = 50) -> int:
        execution_ids = list(
            (
                await self.session.scalars(
                    select(WorkflowExecution.id)
                    .where(WorkflowExecution.status == WorkflowExecutionStatus.RUNNING)
                    .order_by(WorkflowExecution.created_at.asc())
                    .limit(limit)
                )
            ).all()
        )
        await self.session.commit()
        reconciled = 0
        for execution_id in execution_ids:
            execution = await self.session.scalar(
                select(WorkflowExecution)
                .where(WorkflowExecution.id == execution_id)
                .with_for_update(skip_locked=True)
            )
            if execution is None:
                await self.session.commit()
                continue
            version = await self.session.get(WorkflowVersion, execution.workflow_version_id)
            assert version is not None
            definition = WorkflowDefinition.model_validate(version.definition)
            steps = list(
                (
                    await self.session.scalars(
                        select(WorkflowStepExecution).where(
                            WorkflowStepExecution.workflow_execution_id == execution.id
                        )
                    )
                ).all()
            )
            now = await database_now(self.session)
            for step in steps:
                if step.job_id is not None and step.status not in _TERMINAL_STEP:
                    job = await self.session.get(Job, step.job_id)
                    if job is not None:
                        self._sync_step(step, job, now)
            await self.schedule_ready(execution, definition, now)
            await self._finalize(execution, now)
            await self.session.commit()
            reconciled += 1
        return reconciled

    async def schedule_ready(
        self,
        execution: WorkflowExecution,
        definition: WorkflowDefinition,
        now: datetime,
    ) -> None:
        if execution.status is not WorkflowExecutionStatus.RUNNING:
            return
        steps = {
            step.step_id: step
            for step in (
                await self.session.scalars(
                    select(WorkflowStepExecution).where(
                        WorkflowStepExecution.workflow_execution_id == execution.id
                    )
                )
            ).all()
        }
        definition_steps = {step.id: step for step in definition.steps}
        fail_fast = definition.failure_strategy is FailureStrategy.FAIL_FAST and any(
            step.status is StepExecutionStatus.FAILED and not step.optional
            for step in steps.values()
        )

        changed = True
        while changed:
            changed = False
            for step_id, step in steps.items():
                if step.status is not StepExecutionStatus.PENDING:
                    continue
                step_def = definition_steps[step_id]
                dependencies = [steps[item] for item in step_def.depends_on]
                if any(item.status not in _TERMINAL_STEP for item in dependencies):
                    continue
                if fail_fast:
                    step.status = StepExecutionStatus.SKIPPED
                    step.completed_at = now
                    step.error = {
                        "code": "workflow_fail_fast",
                        "message": "A required step failed; scheduling stopped.",
                    }
                    changed = True
                    continue

                condition_result = True
                if step_def.condition is not None:
                    condition_result = self._evaluate_condition(step_def.condition, steps)
                step.condition_result = condition_result
                if not condition_result:
                    step.status = StepExecutionStatus.SKIPPED
                    step.completed_at = now
                    changed = True
                    continue
                if step_def.condition is None and any(
                    item.status is not StepExecutionStatus.COMPLETED for item in dependencies
                ):
                    step.status = StepExecutionStatus.SKIPPED
                    step.completed_at = now
                    step.error = {
                        "code": "dependency_failed",
                        "message": "A dependency did not complete successfully.",
                    }
                    changed = True
                    continue

                try:
                    payload = self._resolve_payload(step_def, steps)
                except KeyError as exc:
                    step.status = StepExecutionStatus.FAILED
                    step.completed_at = now
                    step.error = {
                        "code": "missing_dependency_output",
                        "message": f"Missing workflow output reference: {exc}",
                    }
                    changed = True
                    continue

                queue = await self.session.get(Queue, step_def.queue_id)
                if queue is None:
                    step.status = StepExecutionStatus.FAILED
                    step.completed_at = now
                    step.error = {
                        "code": "queue_not_found",
                        "message": f"Queue {step_def.queue_id} was not found.",
                    }
                    changed = True
                    continue

                job = build_job(
                    JobCreate(
                        name=f"{definition.name}/{step_def.id}"[:255],
                        task_type=step_def.task_type,
                        queue_id=step_def.queue_id,
                        payload=payload,
                        metadata={
                            "workflow_id": str(execution.workflow_id),
                            "workflow_execution_id": str(execution.id),
                            "workflow_step_id": step_def.id,
                        },
                        timeout_seconds=step_def.timeout_seconds,
                        retry_policy=step_def.retry_policy,
                    ),
                    queue,
                )
                self.session.add(job)
                await self.session.flush()
                apply_transition(job, JobStatus.QUEUED, at=now)
                step.job_id = job.id
                step.status = StepExecutionStatus.SCHEDULED
                step.scheduled_at = now
                changed = True

    def _sync_step(self, step: WorkflowStepExecution, job: Job, now: datetime) -> None:
        if job.status is JobStatus.COMPLETED:
            step.status = StepExecutionStatus.COMPLETED
            step.output = job.result
            step.completed_at = job.completed_at or now
        elif job.status is JobStatus.FAILED:
            step.status = StepExecutionStatus.FAILED
            step.error = job.error
            step.completed_at = job.completed_at or now
        elif job.status is JobStatus.CANCELLED:
            step.status = StepExecutionStatus.CANCELLED
            step.completed_at = job.cancelled_at or now
        elif job.status is JobStatus.RUNNING:
            step.status = StepExecutionStatus.RUNNING
            step.started_at = step.started_at or job.started_at
        elif job.status in {JobStatus.QUEUED, JobStatus.RETRY_WAIT}:
            step.status = StepExecutionStatus.SCHEDULED

    async def _finalize(self, execution: WorkflowExecution, now: datetime) -> None:
        if execution.status.is_terminal:
            return
        steps = list(
            (
                await self.session.scalars(
                    select(WorkflowStepExecution).where(
                        WorkflowStepExecution.workflow_execution_id == execution.id
                    )
                )
            ).all()
        )
        if not steps or any(step.status not in _TERMINAL_STEP for step in steps):
            return
        failed = [
            step
            for step in steps
            if step.status is StepExecutionStatus.FAILED and not step.optional
        ]
        execution.status = (
            WorkflowExecutionStatus.FAILED if failed else WorkflowExecutionStatus.COMPLETED
        )
        execution.completed_at = now
        if failed:
            execution.failure_reason = "step_failed"
            execution.error = {
                "code": "step_failed",
                "message": "One or more workflow steps failed.",
                "steps": [step.step_id for step in failed],
            }
        workflow = await self.session.get(Workflow, execution.workflow_id)
        if workflow is not None:
            target = WorkflowStatus.FAILED if failed else WorkflowStatus.COMPLETED
            if can_transition_workflow(workflow.status, target):
                workflow.status = target
        await emit_webhook(
            self.session,
            "workflow.failed" if failed else "workflow.completed",
            {
                "workflow_id": str(execution.workflow_id),
                "execution_id": str(execution.id),
                "status": execution.status.value,
                "failed_steps": [step.step_id for step in failed],
            },
            owner_id=workflow.owner_id if workflow is not None else None,
        )
        duration_seconds = (
            max(0.0, (now - execution.started_at).total_seconds())
            if execution.started_at is not None
            else 0.0
        )
        record_workflow_execution(execution.status.value, duration_seconds)

    def _evaluate_condition(
        self, condition: WorkflowCondition, steps: dict[str, WorkflowStepExecution]
    ) -> bool:
        if condition.kind == "step_status":
            step = steps[condition.step or ""]
            return step.status in set(condition.statuses or [])
        if condition.kind == "step_output":
            step = steps[condition.step or ""]
            try:
                value = self._resolve_path(step.output, condition.path)
            except KeyError:
                return condition.operator == "not_equals"
            if condition.operator == "exists":
                return True
            if condition.operator == "equals":
                return bool(value == condition.value)
            if condition.operator == "not_equals":
                return bool(value != condition.value)
            if condition.operator == "in":
                return bool(isinstance(condition.value, list) and value in condition.value)
            return False
        if condition.kind == "all":
            return all(self._evaluate_condition(item, steps) for item in condition.conditions)
        if condition.kind == "any":
            return any(self._evaluate_condition(item, steps) for item in condition.conditions)
        return not self._evaluate_condition(condition.conditions[0], steps)

    def _resolve_payload(
        self, step: WorkflowStepDefinition, steps: dict[str, WorkflowStepExecution]
    ) -> Any:
        payload = step.payload
        if isinstance(payload, dict):
            payload = dict(payload)
        if not step.input_from:
            return payload
        if not isinstance(payload, dict):
            payload = {}
        for key, reference in step.input_from.items():
            source = steps[reference.step]
            payload[key] = self._resolve_path(source.output, reference.path)
        return payload

    def _resolve_path(self, value: Any, path: list[str | int]) -> Any:
        current = value
        for part in path:
            if isinstance(current, dict):
                current = current[part]
            elif isinstance(current, list):
                current = current[int(part)]
            else:
                raise KeyError(part)
        return current
