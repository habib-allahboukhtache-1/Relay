import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from relay.models.observability import AlertSeverity, AlertState
from relay.schemas.common import Page

ALERT_METRICS = (
    "queue_backlog",
    "jobs_failure_rate",
    "dead_letter_count",
    "offline_workers",
    "online_workers",
    "retry_wait_jobs",
    "timeout_count",
    "webhook_failed_count",
    "api_error_rate",
    "api_avg_latency_ms",
)


class AlertOperator(StrEnum):
    GT = "GT"
    GTE = "GTE"
    LT = "LT"
    LTE = "LTE"


class AlertRuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    metric: str = Field(pattern=r"^[a-z0-9_]+$", max_length=50)
    operator: AlertOperator
    threshold: float
    window_seconds: int = Field(default=300, ge=0, le=86_400)
    severity: AlertSeverity = AlertSeverity.WARNING
    cooldown_seconds: int = Field(default=300, ge=0, le=86_400)
    enabled: bool = True
    notification_url: str | None = Field(default=None, max_length=2000)


class AlertRuleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    metric: str | None = Field(default=None, pattern=r"^[a-z0-9_]+$", max_length=50)
    operator: AlertOperator | None = None
    threshold: float | None = None
    window_seconds: int | None = Field(default=None, ge=0, le=86_400)
    severity: AlertSeverity | None = None
    cooldown_seconds: int | None = Field(default=None, ge=0, le=86_400)
    enabled: bool | None = None
    notification_url: str | None = Field(default=None, max_length=2000)


class AlertRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    metric: str
    operator: str
    threshold: float
    window_seconds: int
    severity: AlertSeverity
    cooldown_seconds: int
    enabled: bool
    notification_url: str | None
    created_at: datetime
    updated_at: datetime


class AlertRulePage(Page[AlertRuleRead]):
    pass


class AlertInstanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_id: uuid.UUID
    state: AlertState
    value: float | None
    started_at: datetime
    last_evaluated_at: datetime
    resolved_at: datetime | None
    acknowledged_at: datetime | None
    notification_sent_at: datetime | None


class AlertInstancePage(Page[AlertInstanceRead]):
    pass


class AlertNotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    instance_id: uuid.UUID
    url: str
    status: str
    attempts: int
    next_attempt_at: datetime | None
    last_attempt_at: datetime | None
    response_status: int | None
    error: str | None
    payload: dict[str, JsonValue]
    created_at: datetime
