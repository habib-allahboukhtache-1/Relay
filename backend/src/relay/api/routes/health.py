import time

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from relay.db.session import engine
from relay.infrastructure.redis import redis_client
from relay.schemas.health import HealthResponse, ReadinessDetail, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health/live", response_model=HealthResponse, status_code=status.HTTP_200_OK)
async def liveness() -> HealthResponse:
    return HealthResponse(status="healthy")


async def _check_postgres() -> ReadinessDetail:
    started = time.perf_counter()
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        latency = (time.perf_counter() - started) * 1000
        return ReadinessDetail(status="healthy", latency_ms=round(latency, 2))
    except Exception as exc:  # noqa: BLE001 - report any dependency failure
        return ReadinessDetail(status="unhealthy", error=str(exc))


async def _check_redis() -> ReadinessDetail:
    started = time.perf_counter()
    try:
        pong = await redis_client.ping()
        latency = (time.perf_counter() - started) * 1000
        if pong:
            return ReadinessDetail(status="healthy", latency_ms=round(latency, 2))
        return ReadinessDetail(status="unhealthy", error="Redis PING returned no response")
    except Exception as exc:  # noqa: BLE001 - report any dependency failure
        return ReadinessDetail(status="unhealthy", error=str(exc))


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse}},
)
async def readiness(response: Response) -> ReadinessResponse:
    checks = {
        "postgres": await _check_postgres(),
        "redis": await _check_redis(),
    }
    healthy = all(check.status == "healthy" for check in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="healthy" if healthy else "unhealthy", checks=checks)
