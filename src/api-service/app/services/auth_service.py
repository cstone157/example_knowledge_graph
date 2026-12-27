"""Password hashing and JWT helpers for API authentication."""

from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

import bcrypt
from jose import JWTError, jwt

from app.core.config import settings


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string")

    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("Password must not exceed 72 UTF-8 bytes")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    if not isinstance(password, str) or not isinstance(password_hash, str):
        return False
    try:
        password_bytes = password.encode("utf-8")
        if len(password_bytes) > 72:
            return False
        return bcrypt.checkpw(password_bytes, password_hash.encode("utf-8"))
    except (ValueError, TypeError, UnicodeEncodeError):
        return False


def create_access_token(
    subject: str | int | Mapping[str, Any],
    expires_delta: timedelta | None = None,
    role: str | None = None,
) -> str:
    """Create a signed JWT access token.

    ``subject`` may be a user ID/username or a claim mapping. Passing a mapping
    is useful for callers that need to include additional claims.
    """
    if isinstance(subject, Mapping):
        claims = dict(subject)
    else:
        claims: dict[str, Any] = {"sub": str(subject)}

    now = datetime.now(timezone.utc)
    lifetime = expires_delta or timedelta(minutes=settings.jwt_expiration_minutes)
    claims.update({"iat": now, "exp": now + lifetime})
    if role is not None:
        claims["role"] = role

    return jwt.encode(claims, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and cryptographically validate a JWT access token."""
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def validate_access_token(token: str) -> dict[str, Any]:
    """Validate a JWT and return its claims; raise JWTError when invalid."""
    try:
        return decode_access_token(token)
    except JWTError:
        raise


class AuthService:
    """Namespace-style auth service for use by routes and other services."""

    @staticmethod
    def hash_password(password: str) -> str:
        return hash_password(password)

    @staticmethod
    def verify_password(password: str, password_hash: str) -> bool:
        return verify_password(password, password_hash)

    @staticmethod
    def create_access_token(
        subject: str | int | Mapping[str, Any],
        expires_delta: timedelta | None = None,
        role: str | None = None,
    ) -> str:
        return create_access_token(subject, expires_delta=expires_delta, role=role)

    @staticmethod
    def decode_access_token(token: str) -> dict[str, Any]:
        return decode_access_token(token)

    @staticmethod
    def validate_access_token(token: str) -> dict[str, Any]:
        return validate_access_token(token)


__all__ = [
    "AuthService",
    "create_access_token",
    "decode_access_token",
    "hash_password",
    "validate_access_token",
    "verify_password",
]
