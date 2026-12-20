import asyncio
import hmac
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from relay.core.config import settings
from relay.core.security import generate_session_token, hash_session_token
from relay.models.identity import User, UserSession
from relay.services.clock import database_now
from relay.services.errors import (
    EmailAlreadyExistsError,
    SignupClosedError,
    SignupCodeInvalidError,
    UserAuthenticationError,
    UserInactiveError,
)

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash("relay-dummy-password")


class IdentityService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def signup(
        self,
        *,
        email: str,
        password: str,
        display_name: str,
        invite_code: str | None,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str, datetime]:
        existing_users = int(await self.session.scalar(select(func.count()).select_from(User)) or 0)
        if existing_users > 0:
            if settings.signup_code is None:
                raise SignupClosedError("Signup is closed. Ask an operator for access.")
            if not invite_code or not hmac.compare_digest(invite_code, settings.signup_code):
                raise SignupCodeInvalidError("The signup code is invalid.")

        normalized = email.strip().lower()
        existing = await self.session.scalar(select(User).where(User.email == normalized))
        if existing is not None:
            raise EmailAlreadyExistsError("An account with that email already exists.")

        user = User(
            email=normalized,
            display_name=display_name.strip(),
            password_hash=await asyncio.to_thread(_hasher.hash, password),
        )
        self.session.add(user)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise EmailAlreadyExistsError("An account with that email already exists.") from exc
        token, expires_at = await self._create_session(
            user, user_agent=user_agent, ip_address=ip_address
        )
        await self.session.commit()
        await self.session.refresh(user)
        return user, token, expires_at

    async def login(
        self,
        *,
        email: str,
        password: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str, datetime]:
        normalized = email.strip().lower()
        user = await self.session.scalar(select(User).where(User.email == normalized))
        if user is None:
            try:
                await asyncio.to_thread(_hasher.verify, _DUMMY_HASH, password)
            except (VerifyMismatchError, VerificationError, InvalidHashError):
                pass
            raise UserAuthenticationError()
        try:
            await asyncio.to_thread(_hasher.verify, user.password_hash, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError) as exc:
            raise UserAuthenticationError() from exc
        if not user.is_active:
            raise UserInactiveError("This account is inactive.")

        now = await database_now(self.session)
        user.last_login_at = now
        token, expires_at = await self._create_session(
            user, user_agent=user_agent, ip_address=ip_address
        )
        await self.session.commit()
        await self.session.refresh(user)
        return user, token, expires_at

    async def authenticate(self, token: str) -> User:
        session = await self.session.scalar(
            select(UserSession).where(UserSession.token_hash == hash_session_token(token))
        )
        if session is None or session.revoked_at is not None:
            raise UserAuthenticationError()
        now = await database_now(self.session)
        if session.expires_at <= now:
            raise UserAuthenticationError()
        user = await self.session.get(User, session.user_id)
        if user is None or not user.is_active:
            raise UserInactiveError("This account is inactive.")
        if session.last_seen_at is None or (now - session.last_seen_at).total_seconds() > 300:
            session.last_seen_at = now
            await self.session.commit()
        return user

    async def logout(self, token: str) -> None:
        session = await self.session.scalar(
            select(UserSession).where(UserSession.token_hash == hash_session_token(token))
        )
        if session is None or session.revoked_at is not None:
            return
        session.revoked_at = await database_now(self.session)
        await self.session.commit()

    async def _create_session(
        self,
        user: User,
        *,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[str, datetime]:
        now = await database_now(self.session)
        token = generate_session_token()
        expires_at = now + timedelta(hours=settings.session_ttl_hours)
        self.session.add(
            UserSession(
                user_id=user.id,
                token_hash=hash_session_token(token),
                expires_at=expires_at,
                last_seen_at=now,
                user_agent=(user_agent or "")[:512] or None,
                ip_address=(ip_address or "")[:64] or None,
            )
        )
        return token, expires_at
