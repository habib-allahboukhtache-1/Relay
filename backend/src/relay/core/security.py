import hashlib
import secrets


def generate_worker_token() -> str:
    return secrets.token_urlsafe(32)


def hash_worker_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
