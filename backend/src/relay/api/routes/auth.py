from fastapi import APIRouter, Request, Response, status

from relay.api.deps import SessionDep
from relay.core.config import settings
from relay.infrastructure.redis import redis_client
from relay.schemas.auth import AuthResponse, LoginRequest, SignupRequest, UserRead
from relay.services.errors import RateLimitExceededError, UserAuthenticationError
from relay.services.identity import IdentityService
from relay.services.rate_limit import RateLimiter

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _token(request: Request) -> str | None:
    cookie = request.cookies.get("relay_session")
    if cookie:
        return cookie
    header = request.headers.get("Authorization", "")
    scheme, _, value = header.partition(" ")
    return value if scheme.lower() == "bearer" and value else None


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def _enforce_auth_rate_limit(request: Request) -> None:
    result = await RateLimiter(
        redis_client, limit_per_minute=settings.auth_rate_limit_per_minute
    ).check(f"auth:{_client_ip(request)}")
    if not result.allowed:
        raise RateLimitExceededError(result.retry_after)


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(body: SignupRequest, request: Request, session: SessionDep) -> AuthResponse:
    await _enforce_auth_rate_limit(request)
    user, token, expires_at = await IdentityService(session).signup(
        email=str(body.email),
        password=body.password,
        display_name=body.display_name,
        invite_code=body.invite_code,
        user_agent=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )
    return AuthResponse(
        user=UserRead.model_validate(user), session_token=token, expires_at=expires_at
    )


@router.post("/login", response_model=AuthResponse)
async def login(body: LoginRequest, request: Request, session: SessionDep) -> AuthResponse:
    await _enforce_auth_rate_limit(request)
    user, token, expires_at = await IdentityService(session).login(
        email=str(body.email),
        password=body.password,
        user_agent=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )
    return AuthResponse(
        user=UserRead.model_validate(user), session_token=token, expires_at=expires_at
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, session: SessionDep) -> Response:
    token = _token(request)
    if token:
        await IdentityService(session).logout(token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserRead)
async def me(request: Request, session: SessionDep) -> UserRead:
    token = _token(request)
    if not token:
        raise UserAuthenticationError()
    return UserRead.model_validate(await IdentityService(session).authenticate(token))
