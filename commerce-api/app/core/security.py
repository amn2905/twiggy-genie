"""Cryptographic helpers: Argon2id, JWT access tokens, opaque tokens, and digests."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# OWASP-aligned Argon2id defaults (memory-hard, salted, constant-time verify).
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,  # 64 MiB
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

JWT_ISSUER = "twiggy-commerce-api"
JWT_AUDIENCE = "twiggy-commerce-api"
MCP_TOKEN_PREFIX = "tg_mcp_"
CONFIRMATION_PREFIX = "tg_conf_"
GROUP_INVITE_PREFIX = "tg_inv_"
GROUP_MEMBER_PREFIX = "tg_grp_"
GROUP_PUBLIC_PREFIX = "grp_"


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    if not password:
        raise ValueError("Password must not be empty.")
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    if not password or not password_hash:
        return False
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_password_rehash(password_hash: str) -> bool:
    """Return True if stored Argon2id parameters should be upgraded."""
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def sha256_hex(raw_value: str) -> str:
    """Compute SHA-256 hex digest for storing confirmation IDs or MCP tokens."""
    if not raw_value:
        raise ValueError("Value to hash must not be empty.")
    return hashlib.sha256(raw_value.encode("utf-8")).hexdigest()


def constant_time_equals(expected: str, supplied: str) -> bool:
    """Constant-time string comparison resistant to timing side-channels."""
    return hmac.compare_digest(expected.encode("utf-8"), supplied.encode("utf-8"))


def generate_opaque_secret(prefix: str = "", nbytes: int = 32) -> str:
    """Generate a cryptographically random URL-safe secret token."""
    raw = secrets.token_urlsafe(nbytes)
    return f"{prefix}{raw}" if prefix else raw


def generate_mcp_token() -> tuple[str, str, str]:
    """Generate a raw MCP bearer token, display prefix, and SHA-256 digest."""
    raw = generate_opaque_secret(prefix=MCP_TOKEN_PREFIX, nbytes=32)
    return raw, raw[:14], sha256_hex(raw)


def generate_confirmation_id() -> tuple[str, str]:
    """Generate a raw single-use confirmation ID and its SHA-256 digest."""
    raw = generate_opaque_secret(prefix=CONFIRMATION_PREFIX, nbytes=32)
    return raw, sha256_hex(raw)


def generate_group_invite_token() -> tuple[str, str]:
    """Generate a raw group-invite token and its SHA-256 digest."""
    raw = generate_opaque_secret(prefix=GROUP_INVITE_PREFIX, nbytes=32)
    return raw, sha256_hex(raw)


def generate_group_member_token() -> tuple[str, str]:
    """Generate a scoped guest/member group token and its SHA-256 digest."""
    raw = generate_opaque_secret(prefix=GROUP_MEMBER_PREFIX, nbytes=32)
    return raw, sha256_hex(raw)


def generate_group_public_id() -> str:
    """Generate an unguessable URL-safe public identifier for a group order."""
    return f"{GROUP_PUBLIC_PREFIX}{secrets.token_urlsafe(9)}"


def create_access_token(
    *,
    user_id: uuid.UUID,
    email: str,
    secret_key: str,
    algorithm: str = "HS256",
    expires_minutes: int = 60,
    jti: str | None = None,
) -> tuple[str, str, datetime]:
    """Sign a short-lived JWT access token with unique jti for logout revocation."""
    if not secret_key or len(secret_key) < 16:
        raise ValueError("JWT_SECRET_KEY must be configured with at least 16 characters.")
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=expires_minutes)
    token_jti = jti or str(uuid.uuid4())
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "jti": token_jti,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "typ": "access",
    }
    encoded = jwt.encode(payload, secret_key, algorithm=algorithm)
    return encoded, token_jti, expires_at


def decode_access_token(
    token: str,
    *,
    secret_key: str,
    algorithm: str = "HS256",
) -> dict[str, Any]:
    """Verify signature, expiration, issuer, audience, and required claims."""
    if not secret_key or len(secret_key) < 16:
        raise ValueError("JWT_SECRET_KEY must be configured with at least 16 characters.")
    payload = jwt.decode(
        token,
        secret_key,
        algorithms=[algorithm],
        audience=JWT_AUDIENCE,
        issuer=JWT_ISSUER,
        options={"require": ["sub", "jti", "exp", "iat"]},
    )
    if payload.get("typ") != "access":
        raise jwt.InvalidTokenError("Invalid token type.")
    return payload
