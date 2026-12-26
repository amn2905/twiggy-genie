"""Optional authenticated server-side multilingual STT proxy (disabled by default).

- Keeps provider credentials strictly server-side (never exposed to browser).
- Requires explicit user `consent: true` flag before forwarding audio.
- Never stores raw audio on disk or logs audio bytes.
- Honestly returns HTTP 503 when no server STT key is configured.
"""

from __future__ import annotations

import base64
import binascii
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import AuthenticatedSession, get_authenticated_session, get_http_client
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/genie/stt", tags=["voice"])

_ALLOWED_MIME = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
}
_MAX_DECODED_AUDIO_BYTES = 2 * 1024 * 1024  # 2 MiB max per utterance


class SttTranscribeRequest(BaseModel):
    audio_base64: str = Field(min_length=16, max_length=2_800_000)
    mime_type: str = Field(default="audio/webm", max_length=64)
    language: str | None = Field(default=None, max_length=16)
    consent: bool = Field(default=False)


class SttTranscribeResponse(BaseModel):
    text: str
    language: str | None = None
    confidence: float | None = None
    provider: str


@router.post("/transcribe", response_model=SttTranscribeResponse)
async def transcribe_audio(
    payload: SttTranscribeRequest,
    _auth: AuthenticatedSession = Depends(get_authenticated_session),
    settings: Settings = Depends(get_settings),
    http_client: httpx.AsyncClient = Depends(get_http_client),
) -> SttTranscribeResponse:
    if not payload.consent:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": {
                    "code": "AUDIO_CONSENT_REQUIRED",
                    "message": "Explicit consent is required before sending audio for server transcription.",
                }
            },
        )
    if not settings.stt_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": {
                    "code": "STT_NOT_CONFIGURED",
                    "message": "Server-side speech transcription is not configured. Please use browser voice input or type your message.",
                }
            },
        )

    base_mime = payload.mime_type.split(";")[0].strip().lower()
    ext = _ALLOWED_MIME.get(base_mime)
    if ext is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={
                "error": {
                    "code": "UNSUPPORTED_AUDIO_TYPE",
                    "message": "Unsupported audio format.",
                }
            },
        )

    try:
        audio_bytes = base64.b64decode(payload.audio_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "INVALID_AUDIO_ENCODING", "message": "Invalid base64 audio payload."}},
        )

    if len(audio_bytes) == 0 or len(audio_bytes) > _MAX_DECODED_AUDIO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail={
                "error": {
                    "code": "AUDIO_TOO_LARGE",
                    "message": "Audio clip must be under 2 MB.",
                }
            },
        )

    data: dict[str, str] = {"model": settings.stt_model}
    if payload.language:
        short = payload.language.split("-")[0].strip().lower()
        if short in {"en", "hi"}:
            data["language"] = short

    url = f"{settings.stt_base_url.rstrip('/')}/audio/transcriptions"
    try:
        resp = await http_client.post(
            url,
            headers={"Authorization": f"Bearer {settings.stt_api_key}"},
            data=data,
            files={"file": (f"utterance.{ext}", audio_bytes, base_mime)},
            timeout=settings.stt_timeout_seconds,
        )
    except httpx.RequestError:
        logger.warning("server_stt_upstream_error")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"error": {"code": "STT_UPSTREAM_ERROR", "message": "Speech transcription service is unreachable."}},
        )

    if resp.status_code == 429:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"error": {"code": "STT_RATE_LIMITED", "message": "Speech transcription is temporarily rate limited."}},
        )
    if resp.status_code >= 400:
        logger.warning("server_stt_http_error", extra={"extra_fields": {"status_code": resp.status_code}})
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"error": {"code": "STT_TRANSCRIBE_FAILED", "message": "Could not transcribe audio clip."}},
        )

    body = resp.json() if resp.content else {}
    text = str(body.get("text") or "").strip()
    detected = str(body.get("language")).strip() if body.get("language") else None
    return SttTranscribeResponse(
        text=text,
        language=detected,
        confidence=None,  # Provider does not guarantee calibrated word confidence.
        provider=settings.stt_model,
    )
