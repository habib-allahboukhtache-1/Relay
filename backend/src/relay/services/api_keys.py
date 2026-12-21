import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from relay.core.security import api_key_prefix, generate_api_key, hash_api_key
from relay.domain.scopes import ALLOWED_SCOPES
from relay.models.api_key import ApiKey
from relay.schemas.api_keys import ApiKeyCreate, ApiKeyRotate
from relay.services.clock import database_now
from relay.services.errors import (
    ApiKeyAuthenticationError,
    ApiKeyExpiredError,
    ApiKeyRevokedError,
    NotFoundError,
)


class ApiKeyService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self, data: ApiKeyCreate, *, owner_id: uuid.UUID | None = None
    ) -> tuple[ApiKey, str]:
        secret = generate_api_key()
        key = ApiKey(
            owner_id=owner_id,
            name=data.name,
            description=data.description,
            key_prefix=api_key_prefix(secret),
            key_hash=hash_api_key(secret),
            scopes=[scope.value for scope in data.scopes],
            expires_at=data.expires_at,
        )
        self.session.add(key)
        await self.session.commit()
        await self.session.refresh(key)
        return key, secret

    async def list_keys(
        self, *, limit: int = 20, offset: int = 0, owner_id: uuid.UUID | None = None
    ) -> tuple[list[ApiKey], int]:
        statement = select(ApiKey)
        count_statement = select(func.count()).select_from(ApiKey)
        if owner_id is not None:
            statement = statement.where(ApiKey.owner_id == owner_id)
            count_statement = count_statement.where(ApiKey.owner_id == owner_id)
        total = await self.session.scalar(count_statement)
        items = list(
            (
                await self.session.scalars(
                    statement.order_by(ApiKey.created_at.desc(), ApiKey.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0

    async def get(self, key_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> ApiKey:
        key = await self.session.get(ApiKey, key_id)
        if key is None or (owner_id is not None and key.owner_id != owner_id):
            raise NotFoundError(f"API key {key_id} was not found.")
        return key

    async def revoke(self, key_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> ApiKey:
        key = await self.session.get(ApiKey, key_id, with_for_update=True)
        if key is None or (owner_id is not None and key.owner_id != owner_id):
            raise NotFoundError(f"API key {key_id} was not found.")
        if key.revoked_at is None:
            key.revoked_at = await database_now(self.session)
            await self.session.commit()
            await self.session.refresh(key)
        return key

    async def rotate(
        self, key_id: uuid.UUID, data: ApiKeyRotate, *, owner_id: uuid.UUID | None = None
    ) -> tuple[ApiKey, str]:
        old = await self.session.get(ApiKey, key_id, with_for_update=True)
        if old is None or (owner_id is not None and old.owner_id != owner_id):
            raise NotFoundError(f"API key {key_id} was not found.")
        if old.revoked_at is not None:
            raise ApiKeyRevokedError()
        now = await database_now(self.session)
        old.revoked_at = now
        secret = generate_api_key()
        replacement = ApiKey(
            owner_id=old.owner_id,
            name=data.name or old.name,
            description=old.description,
            key_prefix=api_key_prefix(secret),
            key_hash=hash_api_key(secret),
            scopes=old.scopes,
            expires_at=data.expires_at if data.expires_at is not None else old.expires_at,
        )
        self.session.add(replacement)
        await self.session.commit()
        await self.session.refresh(replacement)
        return replacement, secret

    async def ensure_bootstrap(
        self,
        secret: str,
        *,
        name: str = "bootstrap",
        scopes: list[str] | None = None,
    ) -> ApiKey:
        """Create a key from an operator-provided secret if it does not exist.

        Used on first boot of managed environments where shell access is not
        available. The secret is never logged or returned.
        """

        if not secret.startswith("rk_") or len(secret) < 20:
            raise ValueError("RELAY_BOOTSTRAP_API_KEY must be a Relay API key (rk_...).")
        key_hash = hash_api_key(secret)
        existing = await self.session.scalar(select(ApiKey).where(ApiKey.key_hash == key_hash))
        if existing is not None:
            return existing
        key = ApiKey(
            name=name,
            description="Bootstrap key from deployment environment.",
            key_prefix=api_key_prefix(secret),
            key_hash=key_hash,
            scopes=sorted(scopes or ALLOWED_SCOPES),
        )
        self.session.add(key)
        await self.session.commit()
        await self.session.refresh(key)
        return key

    async def authenticate(self, secret: str) -> ApiKey:
        key = await self.session.scalar(
            select(ApiKey).where(ApiKey.key_hash == hash_api_key(secret))
        )
        if key is None:
            raise ApiKeyAuthenticationError("The API key is invalid.")
        now = await database_now(self.session)
        if key.revoked_at is not None:
            raise ApiKeyRevokedError()
        if key.expires_at is not None and key.expires_at <= now:
            raise ApiKeyExpiredError()
        key.last_used_at = now
        await self.session.commit()
        return key
