import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator

from relay.domain.webhooks import validate_webhook_events
from relay.models.webhook import WebhookDeliveryStatus
from relay.schemas.common import Page


class WebhookCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    url: str = Field(min_length=1, max_length=2000)
    events: list[str] = Field(min_length=1, max_length=30)
    enabled: bool = True
    timeout_seconds: int = Field(default=10, ge=1, le=30)
    max_attempts: int = Field(default=5, ge=1, le=10)

    @field_validator("events")
    @classmethod
    def events_are_known(cls, value: list[str]) -> list[str]:
        return validate_webhook_events(value)


class WebhookUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    url: str | None = Field(default=None, min_length=1, max_length=2000)
    events: list[str] | None = Field(default=None, min_length=1, max_length=30)
    enabled: bool | None = None
    timeout_seconds: int | None = Field(default=None, ge=1, le=30)
    max_attempts: int | None = Field(default=None, ge=1, le=10)

    @field_validator("events")
    @classmethod
    def events_are_known(cls, value: list[str] | None) -> list[str] | None:
        return validate_webhook_events(value) if value is not None else None


class WebhookRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    url: str
    events: list[str]
    enabled: bool
    timeout_seconds: int
    max_attempts: int
    last_success_at: datetime | None
    last_failure_at: datetime | None
    created_at: datetime
    updated_at: datetime


class WebhookCreated(WebhookRead):
    secret: str


class WebhookSecretRotated(BaseModel):
    secret: str
    previous_secret_expires_at: datetime


class WebhookPage(Page[WebhookRead]):
    pass


class WebhookDeliveryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    endpoint_id: uuid.UUID
    event_id: uuid.UUID
    event_type: str
    payload: dict[str, JsonValue]
    status: WebhookDeliveryStatus
    attempt_count: int
    next_attempt_at: datetime | None
    last_attempt_at: datetime | None
    delivered_at: datetime | None
    response_status: int | None
    response_body: str | None
    error: str | None
    created_at: datetime
    updated_at: datetime


class WebhookDeliveryPage(Page[WebhookDeliveryRead]):
    pass
