from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    service: str = "relay-api"


class ReadinessDetail(BaseModel):
    status: str
    latency_ms: float | None = None
    error: str | None = None


class ReadinessResponse(BaseModel):
    status: str
    checks: dict[str, ReadinessDetail]
