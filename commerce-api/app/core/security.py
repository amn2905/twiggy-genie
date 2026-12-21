"""Cryptographic helpers: Argon2id password hashing and SHA-256 token digests."""

from __future__ import annotations

import hashlib
import secrets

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


def generate_opaque_secret(prefix: str = "", nbytes: int = 32) -> str:
    """Generate a cryptographically random URL-safe secret token."""
    raw = secrets.token_urlsafe(nbytes)
    return f"{prefix}{raw}" if prefix else raw
