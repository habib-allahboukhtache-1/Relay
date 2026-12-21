import uuid
from datetime import datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from relay.core.config import settings
from relay.models.assignment import JobAssignment
from relay.models.assignment_status import AssignmentStatus
from relay.models.dead_letter import DeadLetterEntry
from relay.models.job import Job
from relay.models.job_status import JobStatus
from relay.models.observability import (
    AlertInstance,
    AlertNotification,
    AlertNotificationStatus,
    AlertRule,
    AlertState,
    ApiRequestRollup,
)
from relay.models.webhook import WebhookDelivery, WebhookDeliveryStatus, WebhookEndpoint
from relay.models.worker import Worker
from relay.models.worker_status import WorkerStatus
from relay.schemas.alerts import AlertOperator, AlertRuleCreate, AlertRuleUpdate
from relay.services.clock import database_now
from relay.services.errors import ConflictError, NotFoundError
from relay.services.webhook_security import validate_webhook_url


class AlertService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_rule(
        self, data: AlertRuleCreate, *, owner_id: uuid.UUID | None = None
    ) -> AlertRule:
        rule = AlertRule(owner_id=owner_id, **data.model_dump())
        self.session.add(rule)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("An alert rule with that name already exists.") from exc
        await self.session.refresh(rule)
        return rule

    async def list_rules(
        self, *, limit: int = 20, offset: int = 0, owner_id: uuid.UUID | None = None
    ) -> tuple[list[AlertRule], int]:
        conditions = []
        if owner_id is not None:
            conditions.append(AlertRule.owner_id == owner_id)
        total = await self.session.scalar(
            select(func.count()).select_from(AlertRule).where(*conditions)
        )
        items = list(
            (
                await self.session.scalars(
                    select(AlertRule)
                    .where(*conditions)
                    .order_by(AlertRule.name.asc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0

    async def get_rule(self, rule_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> AlertRule:
        rule = await self.session.get(AlertRule, rule_id)
        if rule is None or (owner_id is not None and rule.owner_id != owner_id):
            raise NotFoundError(f"Alert rule {rule_id} was not found.")
        return rule

    async def update_rule(
        self, rule_id: uuid.UUID, data: AlertRuleUpdate, *, owner_id: uuid.UUID | None = None
    ) -> AlertRule:
        rule = await self.session.get(AlertRule, rule_id, with_for_update=True)
        if rule is None or (owner_id is not None and rule.owner_id != owner_id):
            raise NotFoundError(f"Alert rule {rule_id} was not found.")
        changes = data.model_dump(exclude_unset=True)
        if "operator" in changes:
            changes["operator"] = (
                changes["operator"].value
                if hasattr(changes["operator"], "value")
                else changes["operator"]
            )
        for field, value in changes.items():
            setattr(rule, field, value)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("An alert rule with that name already exists.") from exc
        await self.session.refresh(rule)
        return rule

    async def set_enabled(
        self, rule_id: uuid.UUID, *, enabled: bool, owner_id: uuid.UUID | None = None
    ) -> AlertRule:
        rule = await self.session.get(AlertRule, rule_id, with_for_update=True)
        if rule is None or (owner_id is not None and rule.owner_id != owner_id):
            raise NotFoundError(f"Alert rule {rule_id} was not found.")
        rule.enabled = enabled
        await self.session.commit()
        await self.session.refresh(rule)
        return rule

    async def list_instances(
        self,
        *,
        state: AlertState | None = None,
        rule_id: uuid.UUID | None = None,
        limit: int = 20,
        offset: int = 0,
        owner_id: uuid.UUID | None = None,
    ) -> tuple[list[AlertInstance], int]:
        conditions = []
        if state is not None:
            conditions.append(AlertInstance.state == state)
        if rule_id is not None:
            conditions.append(AlertInstance.rule_id == rule_id)
        if owner_id is not None:
            conditions.append(
                AlertInstance.rule_id.in_(
                    select(AlertRule.id).where(AlertRule.owner_id == owner_id)
                )
            )
        total = await self.session.scalar(
            select(func.count()).select_from(AlertInstance).where(*conditions)
        )
        items = list(
            (
                await self.session.scalars(
                    select(AlertInstance)
                    .where(*conditions)
                    .order_by(AlertInstance.started_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0

    async def acknowledge(
        self, instance_id: uuid.UUID, *, owner_id: uuid.UUID | None = None
    ) -> AlertInstance:
        instance = await self.session.get(AlertInstance, instance_id, with_for_update=True)
        if instance is None:
            raise NotFoundError(f"Alert instance {instance_id} was not found.")
        await self._require_instance_owner(instance, owner_id=owner_id)
        instance.acknowledged_at = await database_now(self.session)
        await self.session.commit()
        await self.session.refresh(instance)
        return instance

    async def resolve(
        self, instance_id: uuid.UUID, *, owner_id: uuid.UUID | None = None
    ) -> AlertInstance:
        instance = await self.session.get(AlertInstance, instance_id, with_for_update=True)
        if instance is None:
            raise NotFoundError(f"Alert instance {instance_id} was not found.")
        await self._require_instance_owner(instance, owner_id=owner_id)
        if instance.state in {AlertState.PENDING, AlertState.FIRING}:
            instance.state = AlertState.RESOLVED
            instance.resolved_at = await database_now(self.session)
            await self.session.commit()
            await self.session.refresh(instance)
        return instance

    async def list_notifications(
        self, *, limit: int = 20, offset: int = 0, owner_id: uuid.UUID | None = None
    ) -> tuple[list[AlertNotification], int]:
        conditions = []
        if owner_id is not None:
            conditions.append(
                AlertNotification.instance_id.in_(
                    select(AlertInstance.id).where(
                        AlertInstance.rule_id.in_(
                            select(AlertRule.id).where(AlertRule.owner_id == owner_id)
                        )
                    )
                )
            )
        total = await self.session.scalar(
            select(func.count()).select_from(AlertNotification).where(*conditions)
        )
        items = list(
            (
                await self.session.scalars(
                    select(AlertNotification)
                    .where(*conditions)
                    .order_by(AlertNotification.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0

    async def _require_instance_owner(
        self, instance: AlertInstance, *, owner_id: uuid.UUID | None
    ) -> None:
        if owner_id is None:
            return
        rule = await self.session.get(AlertRule, instance.rule_id)
        if rule is None or rule.owner_id != owner_id:
            raise NotFoundError(f"Alert instance {instance.id} was not found.")

    async def evaluate(self) -> int:
        now = await database_now(self.session)
        rules = list(
            (await self.session.scalars(select(AlertRule).where(AlertRule.enabled.is_(True)))).all()
        )
        evaluated = 0
        for rule in rules:
            value = await self._metric_value(
                rule.metric, rule.window_seconds, now, owner_id=rule.owner_id
            )
            breached = self._compare(value, rule.operator, rule.threshold)
            instance = await self.session.scalar(
                select(AlertInstance)
                .where(
                    AlertInstance.rule_id == rule.id,
                    AlertInstance.state.in_([AlertState.PENDING, AlertState.FIRING]),
                )
                .with_for_update()
            )
            if breached:
                if instance is None:
                    self.session.add(
                        AlertInstance(
                            rule_id=rule.id,
                            state=AlertState.PENDING,
                            value=value,
                            started_at=now,
                            last_evaluated_at=now,
                        )
                    )
                else:
                    instance.value = value
                    instance.last_evaluated_at = now
                    if (
                        instance.state is AlertState.PENDING
                        and (now - instance.started_at).total_seconds() >= rule.window_seconds
                    ):
                        instance.state = AlertState.FIRING
                        await self._queue_notification(rule, instance, now)
            elif instance is not None:
                instance.state = AlertState.RESOLVED
                instance.resolved_at = now
                instance.last_evaluated_at = now
                instance.value = value
            evaluated += 1
        await self.session.commit()
        return evaluated

    async def dispatch_notifications(self, *, limit: int = 10) -> int:
        now = await database_now(self.session)
        due_ids = list(
            (
                await self.session.scalars(
                    select(AlertNotification.id)
                    .where(
                        AlertNotification.status == AlertNotificationStatus.PENDING,
                        (AlertNotification.next_attempt_at.is_(None))
                        | (AlertNotification.next_attempt_at <= now),
                    )
                    .order_by(AlertNotification.created_at.asc())
                    .limit(limit)
                )
            ).all()
        )
        await self.session.commit()
        delivered = 0
        for notification_id in due_ids:
            notification = await self.session.scalar(
                select(AlertNotification)
                .where(AlertNotification.id == notification_id)
                .with_for_update(skip_locked=True)
            )
            if notification is None:
                await self.session.commit()
                continue
            notification.attempts += 1
            notification.last_attempt_at = now
            url = notification.url
            payload = notification.payload
            await self.session.commit()

            response_status: int | None = None
            error: str | None = None
            success = False
            try:
                await validate_webhook_url(
                    url, allow_private=settings.webhook_allow_private_networks
                )
                async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
                    response = await client.post(url, json=payload)
                response_status = response.status_code
                success = 200 <= response.status_code < 300
                if not success:
                    error = f"Notification receiver returned HTTP {response.status_code}."
            except Exception as exc:  # noqa: BLE001 - recorded as notification failure
                error = str(exc)

            notification = await self.session.get(
                AlertNotification, notification_id, with_for_update=True
            )
            assert notification is not None
            notification.response_status = response_status
            notification.error = error
            if success:
                notification.status = AlertNotificationStatus.DELIVERED
                delivered += 1
            elif notification.attempts < 3:
                notification.next_attempt_at = now + timedelta(
                    seconds=min(300, 5 * 2 ** (notification.attempts - 1))
                )
            else:
                notification.status = AlertNotificationStatus.FAILED
            await self.session.commit()
        return delivered

    async def _queue_notification(
        self, rule: AlertRule, instance: AlertInstance, now: datetime
    ) -> None:
        if not rule.notification_url:
            return
        last_notified = await self.session.scalar(
            select(func.max(AlertInstance.notification_sent_at)).where(
                AlertInstance.rule_id == rule.id
            )
        )
        if (
            last_notified is not None
            and (now - last_notified).total_seconds() < rule.cooldown_seconds
        ):
            return
        instance.notification_sent_at = now
        self.session.add(
            AlertNotification(
                instance_id=instance.id,
                url=rule.notification_url,
                payload={
                    "alert_id": str(instance.id),
                    "rule": rule.name,
                    "metric": rule.metric,
                    "value": instance.value,
                    "threshold": rule.threshold,
                    "severity": rule.severity.value,
                    "state": instance.state.value,
                    "started_at": instance.started_at.isoformat(),
                },
                status=AlertNotificationStatus.PENDING,
                next_attempt_at=now,
            )
        )

    async def _metric_value(
        self,
        metric: str,
        window_seconds: int,
        now: datetime,
        *,
        owner_id: uuid.UUID | None = None,
    ) -> float:
        """Compute a metric value.

        When ``owner_id`` is given the metric only counts that owner's
        resources; otherwise it spans the whole platform.
        """

        window_start = now - timedelta(seconds=window_seconds)

        async def count(statement: Any) -> int:
            return int(await self.session.scalar(statement) or 0)

        if metric == "queue_backlog":
            statement = select(func.count()).select_from(Job).where(Job.status == JobStatus.QUEUED)
            if owner_id is not None:
                statement = statement.where(Job.owner_id == owner_id)
            return await count(statement)
        if metric == "retry_wait_jobs":
            statement = select(func.count()).select_from(Job).where(
                Job.status == JobStatus.RETRY_WAIT
            )
            if owner_id is not None:
                statement = statement.where(Job.owner_id == owner_id)
            return await count(statement)
        if metric == "dead_letter_count":
            statement = select(func.count()).select_from(DeadLetterEntry)
            if owner_id is not None:
                statement = statement.join(Job, DeadLetterEntry.job_id == Job.id).where(
                    Job.owner_id == owner_id
                )
            return await count(statement)
        if metric == "offline_workers":
            statement = select(func.count()).select_from(Worker).where(
                Worker.status == WorkerStatus.OFFLINE
            )
            if owner_id is not None:
                statement = statement.where(Worker.owner_id == owner_id)
            return await count(statement)
        if metric == "online_workers":
            statement = (
                select(func.count())
                .select_from(Worker)
                .where(Worker.status.in_([WorkerStatus.ONLINE, WorkerStatus.BUSY]))
            )
            if owner_id is not None:
                statement = statement.where(Worker.owner_id == owner_id)
            return await count(statement)
        if metric == "jobs_failure_rate":
            terminal_statement = (
                select(func.count())
                .select_from(Job)
                .where(
                    Job.status.in_([JobStatus.COMPLETED, JobStatus.FAILED]),
                    Job.completed_at >= window_start,
                )
            )
            failed_statement = (
                select(func.count())
                .select_from(Job)
                .where(Job.status == JobStatus.FAILED, Job.completed_at >= window_start)
            )
            if owner_id is not None:
                terminal_statement = terminal_statement.where(Job.owner_id == owner_id)
                failed_statement = failed_statement.where(Job.owner_id == owner_id)
            terminal = await count(terminal_statement)
            failed = await count(failed_statement)
            return (failed / terminal * 100) if terminal else 0.0
        if metric == "timeout_count":
            statement = (
                select(func.count())
                .select_from(JobAssignment)
                .where(
                    JobAssignment.status == AssignmentStatus.TIMED_OUT,
                    JobAssignment.finished_at >= window_start,
                )
            )
            if owner_id is not None:
                statement = statement.join(Job, JobAssignment.job_id == Job.id).where(
                    Job.owner_id == owner_id
                )
            return await count(statement)
        if metric == "webhook_failed_count":
            statement = (
                select(func.count())
                .select_from(WebhookDelivery)
                .where(
                    WebhookDelivery.status == WebhookDeliveryStatus.FAILED,
                    WebhookDelivery.created_at >= window_start,
                )
            )
            if owner_id is not None:
                statement = statement.join(
                    WebhookEndpoint, WebhookDelivery.endpoint_id == WebhookEndpoint.id
                ).where(WebhookEndpoint.owner_id == owner_id)
            return await count(statement)
        if metric in {"api_error_rate", "api_avg_latency_ms"}:
            # ApiRequestRollup is a platform-wide aggregate with no owner
            # dimension, so these metrics stay global for every rule.
            row = (
                await self.session.execute(
                    select(
                        func.coalesce(func.sum(ApiRequestRollup.request_count), 0),
                        func.coalesce(func.sum(ApiRequestRollup.error_count), 0),
                        func.coalesce(func.sum(ApiRequestRollup.duration_sum_ms), 0),
                    ).where(ApiRequestRollup.bucket_start >= window_start)
                )
            ).one()
            requests, errors, duration = row
            if metric == "api_error_rate":
                return (errors / requests * 100) if requests else 0.0
            return (duration / requests) if requests else 0.0
        return 0.0

    def _compare(self, value: float, operator: str, threshold: float) -> bool:
        if operator == AlertOperator.GT.value:
            return value > threshold
        if operator == AlertOperator.GTE.value:
            return value >= threshold
        if operator == AlertOperator.LT.value:
            return value < threshold
        return value <= threshold
