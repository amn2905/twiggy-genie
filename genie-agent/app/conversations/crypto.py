"""Authenticated encryption at rest (Fernet: AES-128-CBC + HMAC-SHA256) for confirmation IDs."""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken


class CryptoConfigError(RuntimeError):
    """Raised when GENIE_ENCRYPTION_KEY is missing or invalid."""


class ConfirmationCipher:
    """Encrypts/decrypts pending confirmation IDs; fails closed if unconfigured."""

    def __init__(self, key: str) -> None:
        cleaned = (key or "").strip()
        if not cleaned or "replace_with" in cleaned.lower():
            raise CryptoConfigError(
                "GENIE_ENCRYPTION_KEY must be set to a valid Fernet key."
            )
        try:
            self._fernet = Fernet(cleaned.encode("utf-8"))
        except Exception as exc:
            raise CryptoConfigError(
                "GENIE_ENCRYPTION_KEY is not a valid base64url 32-byte Fernet key."
            ) from exc

    def encrypt(self, raw_confirmation_id: str) -> str:
        if not raw_confirmation_id:
            raise ValueError("Confirmation ID must not be empty.")
        return self._fernet.encrypt(raw_confirmation_id.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("Pending confirmation secret could not be decrypted.") from exc
