"""Server-Sent Events streaming chat endpoint: POST /api/genie/chat/stream."""

from __future__ import annotations

import logging
import uuid

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.agent.orchestrator import GenieOrchestrator
from app.api.deps import (
    AuthenticatedSession,
    get_authenticated_session,
    get_cipher,
    get_db,
    get_http_client,
)
from app.config import Settings, get_settings
from app.conversations import repository as repo
from app.conversations.crypto import ConfirmationCipher
from app.conversations.schemas import ChatStreamRequest
from app.conversations.service import NullPreferenceMemory
from app.llm.base import LLMProviderError
from app.llm.factory import build_llm_provider
from app.mcp.client import open_mcp_client
from app.mcp.token_bridge import AuthBridgeError, ephemeral_mcp_token_session
from app.memory.preference_memory import CommerceApiPreferenceMemory
from app.observability.logging import request_id_ctx
from app.observability.metrics import RateLimitError, UserRequestLimiter
from app.streaming.sse import format_sse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/genie/chat", tags=["chat"])


def _derive_title(message: str) -> str:
    cleaned = " ".join(message.strip().split())
    return (cleaned[:57] + "...") if len(cleaned) > 60 else (cleaned or "New Order Chat")


@router.post("/stream")
async def chat_stream(
    payload: ChatStreamRequest,
    request: Request,
    auth: AuthenticatedSession = Depends(get_authenticated_session),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    http_client: httpx.AsyncClient = Depends(get_http_client),
    cipher: ConfirmationCipher = Depends(get_cipher),
) -> StreamingResponse:
    """Stream Genie agent responses, tool traces, previews, and approvals via SSE."""
    user_message = payload.message.strip()
    if not user_message:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": {"code": "VALIDATION_ERROR", "message": "Message must not be blank."}},
        )
    if len(user_message) > settings.max_message_length:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "error": {
                    "code": "MESSAGE_TOO_LONG",
                    "message": f"Message exceeds maximum length of {settings.max_message_length} characters.",
                }
            },
        )

    created_new = False
    if payload.conversation_id is not None:
        conv = repo.get_user_conversation(
            db, user_id=auth.user.user_id, conversation_id=payload.conversation_id
        )
        if conv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error": {"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."}},
            )
    else:
        conv = repo.create_conversation(
            db, user_id=auth.user.user_id, title=_derive_title(user_message)
        )
        created_new = True

    req_id = request_id_ctx.get() or payload.client_request_id or str(uuid.uuid4())
    limiter: UserRequestLimiter = request.app.state.rate_limiter
    llm_override = getattr(request.app.state, "llm_provider_override", None)
    pref_store_override = getattr(request.app.state, "preference_store_override", None)
    preference_store = pref_store_override or (
        CommerceApiPreferenceMemory(
            commerce_api_base_url=settings.commerce_api_base_url,
            http_client=http_client,
            timeout_seconds=min(5.0, settings.http_timeout_seconds),
        )
        if settings.preference_memory_enabled
        else NullPreferenceMemory()
    )

    # Release any read-only DB transaction before entering the long-lived SSE stream
    # (rate-limit wait, ephemeral MCP token exchange, MCP session, and LLM streaming).
    repo.release_idle_transaction(db)

    async def event_generator():
        try:
            async with limiter.acquire(str(auth.user.user_id)):
                llm = llm_override or build_llm_provider(settings, http_client=http_client)
                async with ephemeral_mcp_token_session(
                    auth.raw_jwt, settings, http_client, label=f"genie-{req_id[:8]}"
                ) as ephem_token:
                    async with open_mcp_client(settings, ephem_token.raw_token) as mcp_client:
                        orchestrator = GenieOrchestrator(
                            settings=settings,
                            db=db,
                            llm_provider=llm,
                            cipher=cipher,
                            request_id=req_id,
                            preference_store=preference_store,
                        )
                        async for ev_name, ev_data in orchestrator.run_turn(
                            user=auth.user,
                            conversation=conv,
                            created_new=created_new,
                            user_message=user_message,
                            mcp_client=mcp_client,
                            raw_jwt=auth.raw_jwt,
                            language_preference=payload.language_preference,
                            input_mode=payload.input_mode,
                            stt_confidence=payload.stt_confidence,
                            original_transcript=payload.original_transcript,
                        ):
                            if await request.is_disconnected():
                                logger.info(
                                    "genie_client_disconnected",
                                    extra={"extra_fields": {"conversation_id": str(conv.id)}},
                                )
                                break
                            yield format_sse(ev_name, ev_data)
        except RateLimitError as exc:
            yield format_sse("error", {"code": exc.code, "message": exc.message})
        except (AuthBridgeError, LLMProviderError) as exc:
            yield format_sse("error", {"code": exc.code, "message": exc.message})
        except Exception as exc:
            logger.exception(
                "genie_stream_error",
                extra={"extra_fields": {"conversation_id": str(conv.id), "error_type": type(exc).__name__}},
            )
            yield format_sse(
                "error",
                {
                    "code": "AGENT_ERROR",
                    "message": "An unexpected error occurred while processing your request.",
                },
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "X-Request-ID": req_id,
        },
    )
