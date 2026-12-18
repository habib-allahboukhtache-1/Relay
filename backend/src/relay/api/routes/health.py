import time
from fastapi import APIRouter, status
from sqlalchemy import text

from relay.db.session import engine
from relay.infrastructure.redis import redis_client
from relay.schemas.health import HealthResponse, ReadinessDetail, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health/live", response_model=HealthResponse, status_code=status.HTTP_200_OK)
async def liveness() -> HealthResponse:
    return HealthResponse(status="healthy")


@router.get("/health/ready", response_model=ReadinessResponse, status_code=status.HTTP_200_OK)
async def readiness() -> ReadinessResponse:
    checks: dict[str, ReadinessDetail] = {}
    overall_status = "healthy"

    # PostgreSQL check
    pg_start = time.perf_counter()
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
        pg_latency = (time.perf_counter() - pg_start) * 1000
        checks["postgres"] = ReadinessDetail(status="healthy", latency_ms=round(pg_latency, 2))
    except Exception as e:
        overall_status = "unhealthy"
        checks["postgres"] = ReadinessDetail(status="unhealthy", error=str(e))

    # Redis check
    redis_start = time.perf_counter()
    try:
        pong = await redis_client.ping()
        redis_latency = (time.perf_counter() - redis_start) * 1000
        if pong:
            checks["redis"] = ReadinessDetail(status="healthy", latency_ms=round(redis_latency, 2))
        else:
            overall_status = "unhealthy"
            checks["redis"] = ReadinessDetail(status="unhealthy", error="Redis PING failed")
    except Exception as e:
        overall_status = "unhealthy"
        checks["redis"] = ReadinessDetail(status="unhealthy", error=str(e))

    status_code = status.HTTP_200_OK if overall_status == "healthy" else status.HTTP_503_SERVICE_UNAVAILABLE
    
    # We return the response object; FastAPI serializes it correctly
    return ReadinessResponse(status=overall_status, checks=checks)
