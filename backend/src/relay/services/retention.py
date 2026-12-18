from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.core.config import settings
from relay.models.observability import (
    AlertInstance,
    AlertNotification,
    AlertNotificationStatus,
    AlertState,
    ApiRequestRollup,
    JobLogEntry,
    TraceSpan,
)
from relay.models.webhook import WebhookDelivery, WebhookDeliveryStatus
from relay.services.clock import database_now

_BATCH = 1000


class RetentionService:
    """Bounded telemetry cleanup.

    Job, assignment, schedule, and workflow history is intentionally retained.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def cleanup(self) -> dict[str, int]:
        now = await database_now(self.session)
        log_cutoff = now - timedelta(days=settings.job_log_retention_days)
        trace_cutoff = now - timedelta(days=settings.trace_retention_days)
        rollup_cutoff = now - timedelta(days=settings.api_rollup_retention_days)
        webhook_cutoff = now - timedelta(days=settings.webhook_delivery_retention_days)
        alert_cutoff = now - timedelta(days=settings.alert_history_retention_days)

        results = {
            "job_logs": await self.session.execute(
                delete(JobLogEntry).where(
                    JobLogEntry.id.in_(
                        select(JobLogEntry.id)
                        .where(JobLogEntry.created_at < log_cutoff)
                        .limit(_BATCH)
                    )
                )
            ),
            "trace_spans": await self.session.execute(
                delete(TraceSpan).where(
                    TraceSpan.id.in_(
                        select(TraceSpan.id)
                        .where(TraceSpan.start_time < trace_cutoff)
                        .limit(_BATCH)
                    )
                )
            ),
            "api_rollups": await self.session.execute(
                delete(ApiRequestRollup).where(
                    ApiRequestRollup.id.in_(
                        select(ApiRequestRollup.id)
                        .where(ApiRequestRollup.bucket_start < rollup_cutoff)
                        .limit(_BATCH)
                    )
                )
            ),
            "webhook_deliveries": await self.session.execute(
                delete(WebhookDelivery).where(
                    WebhookDelivery.id.in_(
                        select(WebhookDelivery.id)
                        .where(
                            WebhookDelivery.created_at < webhook_cutoff,
                            WebhookDelivery.status.in_(
                                [
                                    WebhookDeliveryStatus.DELIVERED,
                                    WebhookDeliveryStatus.FAILED,
                                ]
                            ),
                        )
                        .limit(_BATCH)
                    )
                )
            ),
            "alert_notifications": await self.session.execute(
                delete(AlertNotification).where(
                    AlertNotification.id.in_(
                        select(AlertNotification.id)
                        .where(
                            AlertNotification.created_at < alert_cutoff,
                            AlertNotification.status != AlertNotificationStatus.PENDING,
                        )
                        .limit(_BATCH)
                    )
                )
            ),
            "alert_instances": await self.session.execute(
                delete(AlertInstance).where(
                    AlertInstance.id.in_(
                        select(AlertInstance.id)
                        .where(
                            AlertInstance.started_at < alert_cutoff,
                            AlertInstance.state.in_([AlertState.RESOLVED, AlertState.OK]),
                        )
                        .limit(_BATCH)
                    )
                )
            ),
        }
        await self.session.commit()
        return {name: int(getattr(result, "rowcount", 0) or 0) for name, result in results.items()}
