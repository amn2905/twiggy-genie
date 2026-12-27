"""Core Genie agent orchestrator: MCP tool loop, multi-turn cart actions, gate, and SSE."""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.agent.confirmation_gate import (
    GateDecision,
    classify_semantic_gate_reply,
    is_bare_affirmative,
)
from app.agent.context import update_context_from_tool_result
from app.agent.intent_parser import parse_intent
from app.agent.language import resolve_response_language
from app.agent.planner import check_clarification_needed
from app.agent.prompts import build_system_prompt
from app.agent.response_builder import build_structured_response
from app.agent.safety import (
    strip_sensitive_fields,
    validate_tool_arguments,
    wrap_untrusted_tool_output,
)
from app.agent.state_machine import (
    ConversationState,
    initial_preview_state,
    next_state_after_budget_approval,
)
from app.config import Settings
from app.conversations import repository as repo
from app.conversations.crypto import ConfirmationCipher
from app.conversations.models import Conversation, PendingOrderAction
from app.conversations.service import (
    NullPreferenceMemory,
    PreferenceMemoryStore,
    expire_if_stale,
    save_encrypted_preview,
)
from app.memory.preference_memory import (
    detect_preference_command,
    format_preferences_for_prompt,
)
from app.llm.base import (
    ChatMessage,
    LLMProvider,
    LLMProviderError,
    LLMTextDelta,
    LLMToolCallReady,
    LLMUsageUpdate,
    TokenUsage,
    ToolCall,
)
from app.mcp.client import McpClientError, TwiggyMcpClient
from app.mcp.token_bridge import AuthenticatedUserContext
from app.mcp.tool_executor import (
    execute_mcp_tool,
    sanitize_args_summary,
    summarize_tool_output,
)
from app.mcp.tool_registry import build_tool_registry
from app.observability.logging import scrub_text
from app.observability.metrics import estimate_cost_usd
from app.streaming.events import make_sse_event

logger = logging.getLogger(__name__)


def _parse_iso_dt(raw: str) -> datetime:
    return datetime.fromisoformat(raw.replace("Z", "+00:00"))


def _format_preview_message(preview_summary: dict[str, Any], *, ref: str, state: str) -> str:
    items = preview_summary.get("items") or []
    lines = [
        f"Here is your order preview from **{preview_summary.get('restaurant_name', '')}** (ref `{ref}`):"
    ]
    for item in items:
        lines.append(
            f"- {item.get('quantity', 1)}× {item.get('dish_name', '')} — ₹{item.get('line_total_inr', 0)}"
        )
    lines.append(
        f"\nSubtotal: ₹{preview_summary.get('subtotal_inr', 0)} | "
        f"Delivery: ₹{preview_summary.get('delivery_fee_inr', 0)} | "
        f"Service fee: ₹{preview_summary.get('service_fee_inr', 0)} | "
        f"**Total: ₹{preview_summary.get('final_total_inr', 0)}**"
    )
    lines.append(f"ETA: ~{preview_summary.get('eta_minutes', '?')} min | Deliver to: {preview_summary.get('delivery_address', '')}")

    if state == ConversationState.AWAITING_BUDGET_APPROVAL:
        lines.append(
            f"\n⚠️ This total exceeds your saved default budget of ₹{preview_summary.get('saved_default_budget_inr')} "
            f"by **₹{preview_summary.get('budget_excess_inr', 0)}**. "
            "Do you explicitly approve a one-time budget override? (Reply **approve budget** or **cancel**.)"
        )
    elif state == ConversationState.AWAITING_HIGH_VALUE_APPROVAL:
        lines.append(
            f"\n⚠️ This order exceeds the **₹{preview_summary.get('high_value_threshold_inr', 2000)}** high-value threshold "
            f"(total **₹{preview_summary.get('final_total_inr', 0)}**). "
            "Do you explicitly approve this high-value order? (Reply **approve high-value** or **cancel**.)"
        )
    else:
        lines.append(
            "\nAll required checks passed. Reply **confirm** to place this order, or **cancel** to discard."
        )
    return "\n".join(lines)


class GenieOrchestrator:
    """Runs one authenticated, streamed conversational turn over real MCP."""

    def __init__(
        self,
        *,
        settings: Settings,
        db: Session,
        llm_provider: LLMProvider,
        cipher: ConfirmationCipher,
        request_id: str,
        preference_store: PreferenceMemoryStore | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.llm = llm_provider
        self.cipher = cipher
        self.request_id = request_id
        self.preference_store: PreferenceMemoryStore = preference_store or NullPreferenceMemory()

    async def run_turn(
        self,
        *,
        user: AuthenticatedUserContext,
        conversation: Conversation,
        created_new: bool,
        user_message: str,
        mcp_client: TwiggyMcpClient,
        raw_jwt: str | None = None,
        language_preference: str | None = None,
        input_mode: str = "text",
        stt_confidence: float | None = None,
        original_transcript: str | None = None,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        started = time.perf_counter()
        total_input_tokens: int | None = None
        total_output_tokens: int | None = None
        tool_call_count = 0
        assistant_chunks: list[str] = []
        turn_tool_results: list[tuple[str, dict[str, Any]]] = []

        existing_ctx = dict(conversation.context_json or {})
        effective_lang_pref = (
            language_preference
            if language_preference in {"auto", "en", "hi", "hinglish"}
            else (
                user.preferred_language
                if user.preferred_language in {"auto", "en", "hi", "hinglish"}
                else "auto"
            )
        )
        prev_lang = existing_ctx.get("last_detected_language")
        response_language = resolve_response_language(
            user_message,
            preferred=effective_lang_pref,  # type: ignore[arg-type]
            previous_detected=prev_lang if prev_lang in {"en", "hi", "hinglish"} else None,
        )
        if existing_ctx.get("last_detected_language") != response_language:
            repo.update_conversation_state(
                self.db,
                conversation,
                state=conversation.state,
                context_updates={"last_detected_language": response_language},
            )

        if created_new:
            yield make_sse_event(
                "conversation.created",
                {"conversation_id": str(conversation.id), "title": conversation.title},
            )

        user_meta: dict[str, Any] = {"input_mode": "voice" if input_mode == "voice" else "text"}
        if input_mode == "voice":
            if stt_confidence is not None:
                user_meta["stt_confidence"] = round(float(stt_confidence), 4)
            if original_transcript and original_transcript.strip():
                user_meta["original_transcript"] = scrub_text(original_transcript.strip())[:2000]

        user_msg_row = repo.add_message(
            self.db,
            conversation_id=conversation.id,
            role="user",
            content=user_message,
            metadata=user_meta,
        )
        yield make_sse_event(
            "message.started",
            {"conversation_id": str(conversation.id), "user_message_id": str(user_msg_row.id)},
        )
        yield make_sse_event(
            "agent.status",
            {"status": "thinking", "message": "Understanding your food preferences..."},
        )

        # Persist & finalize helper
        def _finish_assistant(
            text: str,
            *,
            metadata: dict[str, Any] | None = None,
            explicit_type: str | None = None,
        ) -> tuple[str, dict[str, Any]]:
            safe_text = scrub_text(text)
            structured = build_structured_response(
                message=safe_text,
                user_message=user_message,
                response_language=response_language,
                tool_results=turn_tool_results,
                conversation_state=conversation.state,
                explicit_type=explicit_type,  # type: ignore[arg-type]
            )
            merged_meta: dict[str, Any] = dict(metadata or {})
            merged_meta.update(
                {
                    "response_type": structured.response_type,
                    "speech_text": structured.speech_text,
                    "response_language": structured.response_language,
                    "structured_data": structured.structured_data,
                    "suggested_actions": [a.model_dump() for a in structured.suggested_actions],
                }
            )
            msg = repo.add_message(
                self.db,
                conversation_id=conversation.id,
                role="assistant",
                content=safe_text,
                metadata=merged_meta,
            )
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            cost = estimate_cost_usd(
                self.settings,
                input_tokens=total_input_tokens,
                output_tokens=total_output_tokens,
            )
            logger.info(
                "genie_turn_completed",
                extra={
                    "extra_fields": {
                        "conversation_id": str(conversation.id),
                        "user_id": str(user.user_id),
                        "provider": self.llm.provider_name,
                        "model": self.llm.model_name,
                        "input_tokens": total_input_tokens,
                        "output_tokens": total_output_tokens,
                        "estimated_cost_usd": cost,
                        "tool_calls": tool_call_count,
                        "total_latency_ms": elapsed_ms,
                    }
                },
            )
            return make_sse_event(
                "message.completed",
                {
                    "conversation_id": str(conversation.id),
                    "message_id": str(msg.id),
                    "state": conversation.state,
                    "status": "completed",
                    "language": response_language,
                    "response_language": structured.response_language,
                    "response_type": structured.response_type,
                    "speech_text": structured.speech_text,
                    "structured_data": structured.structured_data,
                    "suggested_actions": [a.model_dump() for a in structured.suggested_actions],
                    "tool_calls": tool_call_count,
                    "latency_ms": elapsed_ms,
                    "usage": {
                        "input_tokens": total_input_tokens,
                        "output_tokens": total_output_tokens,
                        "estimated_cost_usd": cost,
                    },
                },
            )

        # --- Step 1: Deterministic confirmation / approval gate ---
        pending = expire_if_stale(
            self.db,
            repo.get_active_pending_action(
                self.db, user_id=user.user_id, conversation_id=conversation.id
            ),
        )
        if pending is None and conversation.state in {
            ConversationState.AWAITING_BUDGET_APPROVAL,
            ConversationState.AWAITING_HIGH_VALUE_APPROVAL,
            ConversationState.AWAITING_ORDER_CONFIRMATION,
        }:
            repo.update_conversation_state(self.db, conversation, state=ConversationState.IDLE)

        if pending is not None:
            repo.release_idle_transaction(self.db)
            decision, gate_reason = await classify_semantic_gate_reply(
                user_message,
                state=pending.approval_state,
                llm_provider=self.llm,
                input_mode=input_mode,
                stt_confidence=stt_confidence,
            )
            if decision == GateDecision.DECLINE:
                pending.approval_state = "INVALIDATED"
                self.db.commit()
                repo.update_conversation_state(self.db, conversation, state=ConversationState.IDLE)
                reply = "Cancelled that pending order confirmation. Your cart is unchanged—let me know what you'd like to do next."
                yield make_sse_event("message.delta", {"content": reply})
                yield _finish_assistant(reply, metadata={"gate_decision": "DECLINE"})
                return

            if decision == GateDecision.APPROVE:
                try:
                    raw_conf_id = self.cipher.decrypt(pending.encrypted_confirmation_id)
                except ValueError:
                    pending.approval_state = "FAILED"
                    self.db.commit()
                    repo.update_conversation_state(self.db, conversation, state=ConversationState.ORDER_FAILED)
                    reply = "The pending confirmation could not be verified safely. Please request a fresh order preview."
                    yield make_sse_event("error", {"code": "CONFIRMATION_CORRUPTED", "message": reply})
                    yield make_sse_event("message.delta", {"content": reply})
                    yield _finish_assistant(reply)
                    return

                if pending.approval_state == ConversationState.AWAITING_BUDGET_APPROVAL:
                    yield make_sse_event("tool.started", {"tool": "approve_budget_override", "status": "running"})
                    t0 = time.perf_counter()
                    try:
                        res = await mcp_client.approve_budget_override(raw_conf_id)
                    except McpClientError as exc:
                        dt = int((time.perf_counter() - t0) * 1000)
                        repo.record_tool_event(
                            self.db,
                            conversation_id=conversation.id,
                            message_id=user_msg_row.id,
                            tool_name="approve_budget_override",
                            input_summary={"confirmation_reference": pending.confirmation_reference},
                            output_summary={"error_code": exc.code, "message": exc.message},
                            execution_status="failed",
                            execution_time_ms=dt,
                        )
                        yield make_sse_event("tool.failed", {"tool": "approve_budget_override", "status": "failed", "error": exc.message})
                        yield make_sse_event("error", {"code": exc.code, "message": exc.message})
                        yield make_sse_event("message.delta", {"content": exc.message})
                        yield _finish_assistant(exc.message)
                        return
                    dt = int((time.perf_counter() - t0) * 1000)
                    if res.is_error:
                        err = res.payload.get("error", {})
                        msg = scrub_text(str(err.get("message", "Budget approval failed.")))
                        repo.record_tool_event(
                            self.db,
                            conversation_id=conversation.id,
                            message_id=user_msg_row.id,
                            tool_name="approve_budget_override",
                            input_summary={"confirmation_reference": pending.confirmation_reference},
                            output_summary={"error_code": err.get("code", "ERROR"), "message": msg},
                            execution_status="failed",
                            execution_time_ms=dt,
                        )
                        yield make_sse_event("tool.failed", {"tool": "approve_budget_override", "status": "failed", "error": msg})
                        yield make_sse_event("message.delta", {"content": msg})
                        yield _finish_assistant(msg)
                        return

                    data = res.payload
                    next_st = next_state_after_budget_approval(
                        requires_high_value_confirm=bool(data.get("requires_high_value_confirm")),
                        high_value_approved=bool(data.get("high_value_approved")),
                    )
                    pending.approval_state = next_st
                    self.db.commit()
                    repo.update_conversation_state(self.db, conversation, state=next_st)
                    repo.record_tool_event(
                        self.db,
                        conversation_id=conversation.id,
                        message_id=user_msg_row.id,
                        tool_name="approve_budget_override",
                        input_summary={"confirmation_reference": pending.confirmation_reference},
                        output_summary={"approved": True, "next_state": next_st},
                        execution_status="success",
                        execution_time_ms=dt,
                    )
                    yield make_sse_event("tool.completed", {"tool": "approve_budget_override", "status": "success", "result_summary": "One-time budget override approved."})
                    summary = _format_preview_message(pending.preview_summary, ref=pending.confirmation_reference, state=next_st)
                    if next_st == ConversationState.AWAITING_HIGH_VALUE_APPROVAL:
                        yield make_sse_event(
                            "approval.required",
                            {
                                "type": "high_value",
                                "confirmation_reference": pending.confirmation_reference,
                                "final_total_inr": pending.preview_summary.get("final_total_inr"),
                                "threshold_inr": pending.preview_summary.get("high_value_threshold_inr", 2000),
                            },
                        )
                    else:
                        yield make_sse_event(
                            "order.confirmation.required",
                            {
                                "confirmation_reference": pending.confirmation_reference,
                                "final_total_inr": pending.preview_summary.get("final_total_inr"),
                            },
                        )
                    reply = f"Budget override approved for this order.\n\n{summary}"
                    yield make_sse_event("message.delta", {"content": reply})
                    yield _finish_assistant(reply, metadata={"gate_decision": "BUDGET_APPROVED"})
                    return

                if pending.approval_state == ConversationState.AWAITING_HIGH_VALUE_APPROVAL:
                    yield make_sse_event("tool.started", {"tool": "approve_high_value", "status": "running"})
                    t0 = time.perf_counter()
                    try:
                        res = await mcp_client.approve_high_value(raw_conf_id)
                    except McpClientError as exc:
                        dt = int((time.perf_counter() - t0) * 1000)
                        repo.record_tool_event(
                            self.db,
                            conversation_id=conversation.id,
                            message_id=user_msg_row.id,
                            tool_name="approve_high_value",
                            input_summary={"confirmation_reference": pending.confirmation_reference},
                            output_summary={"error_code": exc.code, "message": exc.message},
                            execution_status="failed",
                            execution_time_ms=dt,
                        )
                        yield make_sse_event("tool.failed", {"tool": "approve_high_value", "status": "failed", "error": exc.message})
                        yield make_sse_event("error", {"code": exc.code, "message": exc.message})
                        yield make_sse_event("message.delta", {"content": exc.message})
                        yield _finish_assistant(exc.message)
                        return
                    dt = int((time.perf_counter() - t0) * 1000)
                    if res.is_error:
                        err = res.payload.get("error", {})
                        msg = scrub_text(str(err.get("message", "High-value approval failed.")))
                        repo.record_tool_event(
                            self.db,
                            conversation_id=conversation.id,
                            message_id=user_msg_row.id,
                            tool_name="approve_high_value",
                            input_summary={"confirmation_reference": pending.confirmation_reference},
                            output_summary={"error_code": err.get("code", "ERROR"), "message": msg},
                            execution_status="failed",
                            execution_time_ms=dt,
                        )
                        yield make_sse_event("tool.failed", {"tool": "approve_high_value", "status": "failed", "error": msg})
                        yield make_sse_event("message.delta", {"content": msg})
                        yield _finish_assistant(msg)
                        return

                    pending.approval_state = ConversationState.AWAITING_ORDER_CONFIRMATION
                    self.db.commit()
                    repo.update_conversation_state(
                        self.db, conversation, state=ConversationState.AWAITING_ORDER_CONFIRMATION
                    )
                    repo.record_tool_event(
                        self.db,
                        conversation_id=conversation.id,
                        message_id=user_msg_row.id,
                        tool_name="approve_high_value",
                        input_summary={"confirmation_reference": pending.confirmation_reference},
                        output_summary={"approved": True, "next_state": "AWAITING_ORDER_CONFIRMATION"},
                        execution_status="success",
                        execution_time_ms=dt,
                    )
                    yield make_sse_event("tool.completed", {"tool": "approve_high_value", "status": "success", "result_summary": "High-value order approval recorded."})
                    yield make_sse_event(
                        "order.confirmation.required",
                        {
                            "confirmation_reference": pending.confirmation_reference,
                            "final_total_inr": pending.preview_summary.get("final_total_inr"),
                        },
                    )
                    summary = _format_preview_message(
                        pending.preview_summary,
                        ref=pending.confirmation_reference,
                        state=ConversationState.AWAITING_ORDER_CONFIRMATION,
                    )
                    reply = f"High-value approval recorded.\n\n{summary}"
                    yield make_sse_event("message.delta", {"content": reply})
                    yield _finish_assistant(reply, metadata={"gate_decision": "HIGH_VALUE_APPROVED"})
                    return

                if pending.approval_state == ConversationState.AWAITING_ORDER_CONFIRMATION:
                    tool_call_count += 1
                    yield make_sse_event("tool.started", {"tool": "place_order", "status": "running"})
                    try:
                        res, dt = await execute_mcp_tool(
                            mcp_client,
                            tool_name="place_order",
                            arguments={"confirmation_id": raw_conf_id},
                            timeout_seconds=self.settings.tool_timeout_seconds,
                        )
                    except McpClientError as exc:
                        pending.approval_state = "FAILED"
                        self.db.commit()
                        repo.update_conversation_state(self.db, conversation, state=ConversationState.ORDER_FAILED)
                        msg = (
                            "Order placement encountered a connection interruption. I will not retry automatically "
                            "to avoid duplicate orders. Please check your order history before trying again."
                        )
                        repo.record_tool_event(
                            self.db,
                            conversation_id=conversation.id,
                            message_id=user_msg_row.id,
                            tool_name="place_order",
                            input_summary={"confirmation_reference": pending.confirmation_reference},
                            output_summary={"error_code": exc.code, "uncertain": exc.uncertain},
                            execution_status="failed",
                            execution_time_ms=0,
                        )
                        yield make_sse_event("tool.failed", {"tool": "place_order", "status": "failed", "error": msg})
                        yield make_sse_event("error", {"code": "ORDER_PLACEMENT_UNCERTAIN", "message": msg})
                        yield make_sse_event("message.delta", {"content": msg})
                        yield _finish_assistant(msg)
                        return

                    summary_text, out_meta = summarize_tool_output("place_order", res)
                    if res.is_error:
                        pending.approval_state = "INVALIDATED"
                        self.db.commit()
                        repo.update_conversation_state(self.db, conversation, state=ConversationState.ORDER_FAILED)
                        repo.record_tool_event(
                            self.db,
                            conversation_id=conversation.id,
                            message_id=user_msg_row.id,
                            tool_name="place_order",
                            input_summary={"confirmation_reference": pending.confirmation_reference},
                            output_summary=out_meta,
                            execution_status="failed",
                            execution_time_ms=dt,
                        )
                        yield make_sse_event("tool.failed", {"tool": "place_order", "status": "failed", "error": summary_text})
                        reply = f"I could not place the order: {summary_text}"
                        yield make_sse_event("message.delta", {"content": reply})
                        yield _finish_assistant(reply)
                        return

                    pending.approval_state = "CONSUMED"
                    self.db.commit()
                    repo.update_conversation_state(
                        self.db,
                        conversation,
                        state=ConversationState.ORDER_PLACED,
                        context_updates={"last_order_id": res.payload.get("order_id")},
                    )
                    repo.record_tool_event(
                        self.db,
                        conversation_id=conversation.id,
                        message_id=user_msg_row.id,
                        tool_name="place_order",
                        input_summary={"confirmation_reference": pending.confirmation_reference},
                        output_summary=out_meta,
                        execution_status="success",
                        execution_time_ms=dt,
                    )
                    yield make_sse_event("tool.completed", {"tool": "place_order", "status": "success", "result_summary": summary_text})
                    safe_order = strip_sensitive_fields(res.payload)
                    turn_tool_results.append(("place_order", safe_order))
                    yield make_sse_event("order.placed", safe_order)
                    reply = (
                        f"Your order **{res.payload.get('order_number')}** from **{res.payload.get('restaurant_name')}** "
                        f"has been placed! Status: **{res.payload.get('status')}**, "
                        f"Total: **₹{res.payload.get('total_payable_inr')}**, "
                        f"ETA: ~{res.payload.get('eta_minutes', '?')} min."
                    )
                    yield make_sse_event("message.delta", {"content": reply})
                    yield _finish_assistant(reply, metadata={"order_id": res.payload.get("order_id")}, explicit_type="order_placed")
                    return

            # Ambiguous response while waiting at a gate: stay safe and ask clearly.
            final_amt = pending.preview_summary.get("final_total_inr", 0)
            if gate_reason == "low_stt_confidence":
                q = (
                    f"I wasn't sure I heard your confirmation clearly (order total: **₹{final_amt}**). "
                    "Please repeat clearly or use the confirmation button below."
                )
            elif pending.approval_state == ConversationState.AWAITING_BUDGET_APPROVAL:
                q = "Please reply clearly to approve the one-time budget override, or say cancel to discard."
            elif pending.approval_state == ConversationState.AWAITING_HIGH_VALUE_APPROVAL:
                q = f"Please reply clearly to approve this order above ₹2,000 (total **₹{final_amt}**), or say cancel to discard."
            else:
                q = f"Please reply clearly to confirm placing your order for **₹{final_amt}**, or say cancel to discard."
            yield make_sse_event("clarification.required", {"question": q, "state": pending.approval_state, "reason": gate_reason})
            yield make_sse_event("message.delta", {"content": q})
            yield _finish_assistant(q, metadata={"gate_decision": "AMBIGUOUS", "gate_reason": gate_reason})
            return

        # --- Step 2: Bare affirmative with NO pending preview ---
        if is_bare_affirmative(user_message):
            reply = "There is no active order preview waiting for confirmation. Ask me to preview your cart first before placing an order."
            yield make_sse_event("message.delta", {"content": reply})
            yield _finish_assistant(reply, metadata={"blocked_no_preview": True})
            return

        # --- Step 2.5: Explicit natural-language preference memory updates / forget requests ---
        pref_cmd = detect_preference_command(user_message, context_json=conversation.context_json)
        if pref_cmd is not None and raw_jwt and self.settings.preference_memory_enabled:
            if pref_cmd.action == "clear":
                ok, deleted = await self.preference_store.clear(
                    raw_jwt=raw_jwt,
                    scope=pref_cmd.clear_scope,
                    category=pref_cmd.category,
                )
                reply = (
                    f"Done — I cleared {pref_cmd.human_summary} ({deleted} record(s) removed). "
                    "Your dietary and allergen safety settings remain unchanged."
                    if ok
                    else "I could not clear your saved preferences right now. Please try again in Settings."
                )
                yield make_sse_event("message.delta", {"content": reply})
                yield _finish_assistant(reply, metadata={"preference_action": "clear", "preference_ok": ok})
                return
            if pref_cmd.category and pref_cmd.value:
                ok, _code = await self.preference_store.save_explicit(
                    raw_jwt=raw_jwt,
                    category=pref_cmd.category,
                    value=pref_cmd.value,
                )
                reply = (
                    f"Got it — I saved your preference for **{pref_cmd.human_summary}**. "
                    "Dietary and allergen safety rules always take priority."
                    if ok
                    else "I could not save that preference right now. You can also manage it anytime in Settings."
                )
                yield make_sse_event("message.delta", {"content": reply})
                yield _finish_assistant(reply, metadata={"preference_action": pref_cmd.action, "preference_ok": ok})
                return

        # --- Step 3: Structured intent & saved-diet conflict / clarification ---
        intent = parse_intent(user_message, saved_diet=user.diet)
        if intent.diet_conflict:
            reply = (
                f"Your saved dietary profile is **{user.diet}**, which conflicts with your request. "
                "I will not modify your profile or bypass safety rules automatically. "
                "Would you like matching options within your current diet, or would you like to update your profile settings first?"
            )
            repo.update_conversation_state(self.db, conversation, state=ConversationState.AWAITING_CLARIFICATION)
            yield make_sse_event("clarification.required", {"question": reply, "reason": "diet_conflict"})
            yield make_sse_event("message.delta", {"content": reply})
            yield _finish_assistant(reply)
            return

        # Deterministic multi-turn cart actions via authenticated non-tool MCP endpoints
        if intent.action in {"quantity_set", "quantity_increment", "remove_last", "clear_cart"}:
            try:
                cart_res, view_dt = await execute_mcp_tool(
                    mcp_client,
                    tool_name="view_cart",
                    arguments={},
                    timeout_seconds=self.settings.tool_timeout_seconds,
                )
            except McpClientError as exc:
                repo.record_tool_event(
                    self.db,
                    conversation_id=conversation.id,
                    message_id=user_msg_row.id,
                    tool_name="view_cart",
                    input_summary={},
                    output_summary={"error_code": exc.code, "message": exc.message},
                    execution_status="failed",
                    execution_time_ms=0,
                )
                yield make_sse_event("error", {"code": exc.code, "message": exc.message})
                yield make_sse_event("message.delta", {"content": exc.message})
                yield _finish_assistant(exc.message)
                return
            view_summary, view_meta = summarize_tool_output("view_cart", cart_res)
            repo.record_tool_event(
                self.db,
                conversation_id=conversation.id,
                message_id=user_msg_row.id,
                tool_name="view_cart",
                input_summary={},
                output_summary=view_meta,
                execution_status="failed" if cart_res.is_error else "success",
                execution_time_ms=view_dt,
            )
            items = (cart_res.payload.get("items") or []) if not cart_res.is_error else []
            if intent.action == "clear_cart":
                yield make_sse_event("tool.started", {"tool": "clear_cart", "status": "running"})
                t0 = time.perf_counter()
                try:
                    act_res = await mcp_client.clear_cart()
                except McpClientError as exc:
                    dt = int((time.perf_counter() - t0) * 1000)
                    repo.record_tool_event(
                        self.db,
                        conversation_id=conversation.id,
                        message_id=user_msg_row.id,
                        tool_name="clear_cart",
                        input_summary={},
                        output_summary={"error_code": exc.code, "message": exc.message},
                        execution_status="failed",
                        execution_time_ms=dt,
                    )
                    yield make_sse_event("tool.failed", {"tool": "clear_cart", "status": "failed", "error": exc.message})
                    yield make_sse_event("error", {"code": exc.code, "message": exc.message})
                    yield make_sse_event("message.delta", {"content": exc.message})
                    yield _finish_assistant(exc.message)
                    return
                dt = int((time.perf_counter() - t0) * 1000)
                repo.invalidate_pending_actions(self.db, user_id=user.user_id, conversation_id=conversation.id)
                repo.update_conversation_state(self.db, conversation, state=ConversationState.IDLE)
                if act_res.is_error:
                    msg = scrub_text(str((act_res.payload.get("error") or {}).get("message", "Could not clear cart.")))
                    repo.record_tool_event(
                        self.db,
                        conversation_id=conversation.id,
                        message_id=user_msg_row.id,
                        tool_name="clear_cart",
                        input_summary={},
                        output_summary={"message": msg},
                        execution_status="failed",
                        execution_time_ms=dt,
                    )
                    yield make_sse_event("tool.failed", {"tool": "clear_cart", "status": "failed", "error": msg})
                    yield make_sse_event("message.delta", {"content": msg})
                    yield _finish_assistant(msg)
                    return
                repo.record_tool_event(
                    self.db,
                    conversation_id=conversation.id,
                    message_id=user_msg_row.id,
                    tool_name="clear_cart",
                    input_summary={},
                    output_summary={"cleared": True},
                    execution_status="success",
                    execution_time_ms=dt,
                )
                yield make_sse_event("tool.completed", {"tool": "clear_cart", "status": "success", "result_summary": "Cleared your cart."})
                reply = "Your cart has been cleared."
                turn_tool_results.append(("view_cart", {"items": [], "subtotal_inr": 0, "delivery_fee_inr": 0, "service_fee_inr": 0, "final_total_inr": 0}))
                yield make_sse_event("message.delta", {"content": reply})
                yield _finish_assistant(reply)
                return

            if not items:
                q = check_clarification_needed(intent, has_cart_items=False, saved_default_budget=user.default_budget)
                repo.update_conversation_state(self.db, conversation, state=ConversationState.AWAITING_CLARIFICATION)
                yield make_sse_event("clarification.required", {"question": q})
                yield make_sse_event("message.delta", {"content": q})
                yield _finish_assistant(q)
                return

            target = items[-1]
            if intent.action == "remove_last":
                yield make_sse_event("tool.started", {"tool": "remove_cart_item", "status": "running"})
                t0 = time.perf_counter()
                try:
                    act_res = await mcp_client.remove_cart_item(str(target["cart_item_id"]))
                except McpClientError as exc:
                    dt = int((time.perf_counter() - t0) * 1000)
                    repo.record_tool_event(
                        self.db,
                        conversation_id=conversation.id,
                        message_id=user_msg_row.id,
                        tool_name="remove_cart_item",
                        input_summary={"dish_name": str(target.get("dish_name", ""))[:80]},
                        output_summary={"error_code": exc.code, "message": exc.message},
                        execution_status="failed",
                        execution_time_ms=dt,
                    )
                    yield make_sse_event("tool.failed", {"tool": "remove_cart_item", "status": "failed", "error": exc.message})
                    yield make_sse_event("error", {"code": exc.code, "message": exc.message})
                    yield make_sse_event("message.delta", {"content": exc.message})
                    yield _finish_assistant(exc.message)
                    return
                dt = int((time.perf_counter() - t0) * 1000)
                repo.invalidate_pending_actions(self.db, user_id=user.user_id, conversation_id=conversation.id)
                repo.update_conversation_state(self.db, conversation, state=ConversationState.IDLE)
                if act_res.is_error:
                    msg = scrub_text(str((act_res.payload.get("error") or {}).get("message", "Could not remove item.")))
                    repo.record_tool_event(
                        self.db,
                        conversation_id=conversation.id,
                        message_id=user_msg_row.id,
                        tool_name="remove_cart_item",
                        input_summary={"dish_name": str(target.get("dish_name", ""))[:80]},
                        output_summary={"message": msg},
                        execution_status="failed",
                        execution_time_ms=dt,
                    )
                    yield make_sse_event("tool.failed", {"tool": "remove_cart_item", "status": "failed", "error": msg})
                    yield make_sse_event("message.delta", {"content": msg})
                    yield _finish_assistant(msg)
                    return
                updated = act_res.payload
                turn_tool_results.append(("view_cart", updated))
                repo.record_tool_event(
                    self.db,
                    conversation_id=conversation.id,
                    message_id=user_msg_row.id,
                    tool_name="remove_cart_item",
                    input_summary={"dish_name": str(target.get("dish_name", ""))[:80]},
                    output_summary={"item_lines": len(updated.get("items", [])), "final_total_inr": updated["pricing"]["total_amount"]},
                    execution_status="success",
                    execution_time_ms=dt,
                )
                yield make_sse_event("tool.completed", {"tool": "remove_cart_item", "status": "success", "result_summary": f"Removed {target['dish_name']}."})
                reply = f"Removed **{target['dish_name']}** from your cart. Updated total: **₹{updated['pricing']['total_amount']}** ({len(updated.get('items', []))} item line(s))."
                yield make_sse_event("message.delta", {"content": reply})
                yield _finish_assistant(reply)
                return

            new_qty = (
                int(intent.quantity)
                if intent.action == "quantity_set" and intent.quantity is not None
                else int(target["quantity"]) + int(intent.quantity or 1)
            )
            yield make_sse_event("tool.started", {"tool": "update_cart_item", "status": "running"})
            t0 = time.perf_counter()
            try:
                act_res = await mcp_client.update_cart_item(str(target["cart_item_id"]), new_qty)
            except McpClientError as exc:
                dt = int((time.perf_counter() - t0) * 1000)
                repo.record_tool_event(
                    self.db,
                    conversation_id=conversation.id,
                    message_id=user_msg_row.id,
                    tool_name="update_cart_item",
                    input_summary={"dish_name": str(target.get("dish_name", ""))[:80], "quantity": new_qty},
                    output_summary={"error_code": exc.code, "message": exc.message},
                    execution_status="failed",
                    execution_time_ms=dt,
                )
                yield make_sse_event("tool.failed", {"tool": "update_cart_item", "status": "failed", "error": exc.message})
                yield make_sse_event("error", {"code": exc.code, "message": exc.message})
                yield make_sse_event("message.delta", {"content": exc.message})
                yield _finish_assistant(exc.message)
                return
            dt = int((time.perf_counter() - t0) * 1000)
            repo.invalidate_pending_actions(self.db, user_id=user.user_id, conversation_id=conversation.id)
            repo.update_conversation_state(self.db, conversation, state=ConversationState.IDLE)
            if act_res.is_error:
                msg = scrub_text(str((act_res.payload.get("error") or {}).get("message", "Could not update quantity.")))
                repo.record_tool_event(
                    self.db,
                    conversation_id=conversation.id,
                    message_id=user_msg_row.id,
                    tool_name="update_cart_item",
                    input_summary={"dish_name": str(target.get("dish_name", ""))[:80], "quantity": new_qty},
                    output_summary={"message": msg},
                    execution_status="failed",
                    execution_time_ms=dt,
                )
                yield make_sse_event("tool.failed", {"tool": "update_cart_item", "status": "failed", "error": msg})
                yield make_sse_event("message.delta", {"content": msg})
                yield _finish_assistant(msg)
                return
            updated = act_res.payload
            turn_tool_results.append(("view_cart", updated))
            repo.record_tool_event(
                self.db,
                conversation_id=conversation.id,
                message_id=user_msg_row.id,
                tool_name="update_cart_item",
                input_summary={"dish_name": str(target.get("dish_name", ""))[:80], "quantity": new_qty},
                output_summary={"item_lines": len(updated.get("items", [])), "final_total_inr": updated["pricing"]["total_amount"]},
                execution_status="success",
                execution_time_ms=dt,
            )
            yield make_sse_event("tool.completed", {"tool": "update_cart_item", "status": "success", "result_summary": f"Updated {target['dish_name']} to {new_qty}."})
            reply = f"Updated **{target['dish_name']}** to quantity **{new_qty}**. New total: **₹{updated['pricing']['total_amount']}** (Subtotal ₹{updated['pricing']['subtotal']}, Delivery ₹{updated['pricing']['delivery_fee']})."
            yield make_sse_event("message.delta", {"content": reply})
            yield _finish_assistant(reply)
            return

        # Track explicit per-message total budget cap (includes delivery + service fees).
        # Never modifies or raises saved profile default_budget enforced by Commerce API.
        active_max_total_inr: int | None = None
        if intent.max_budget_inr is not None:
            active_max_total_inr = int(intent.max_budget_inr)
            repo.update_conversation_state(
                self.db,
                conversation,
                state=conversation.state,
                context_updates={"explicit_max_total_inr": active_max_total_inr},
            )
        else:
            stored_max = (conversation.context_json or {}).get("explicit_max_total_inr")
            if isinstance(stored_max, int) and stored_max > 0:
                active_max_total_inr = stored_max

        # Snapshot existing cart items before a substitution turn so the replaced item is
        # removed ONLY after the new add_to_cart succeeds and passes all guardrails.
        replace_target_item: dict[str, Any] | None = None
        if intent.action == "replace_item":
            try:
                pre_cart_res, _ = await execute_mcp_tool(
                    mcp_client,
                    tool_name="view_cart",
                    arguments={},
                    timeout_seconds=self.settings.tool_timeout_seconds,
                )
                pre_items = (pre_cart_res.payload.get("items") or []) if not pre_cart_res.is_error else []
                low_msg = user_message.lower()
                matched = [
                    it for it in pre_items
                    if isinstance(it, dict) and str(it.get("dish_name", "")).strip().lower()
                    and str(it.get("dish_name", "")).strip().lower() in low_msg
                ]
                if matched:
                    replace_target_item = dict(matched[0])
                elif len(pre_items) == 1 and isinstance(pre_items[0], dict):
                    replace_target_item = dict(pre_items[0])
            except McpClientError:
                replace_target_item = None

        clarification = check_clarification_needed(
            intent,
            has_cart_items=bool(replace_target_item),
            saved_default_budget=user.default_budget,
        )
        if clarification is not None:
            repo.update_conversation_state(self.db, conversation, state=ConversationState.AWAITING_CLARIFICATION)
            yield make_sse_event("clarification.required", {"question": clarification})
            yield make_sse_event("message.delta", {"content": clarification})
            yield _finish_assistant(clarification)
            return

        # --- Step 4: Live MCP tool discovery & LLM tool-calling loop ---
        repo.release_idle_transaction(self.db)
        try:
            mcp_tools = await mcp_client.list_tools()
        except Exception:
            err_msg = "I could not connect to the ordering tools right now. Please try again shortly."
            yield make_sse_event("error", {"code": "MCP_DISCOVERY_FAILED", "message": err_msg})
            yield make_sse_event("message.delta", {"content": err_msg})
            yield _finish_assistant(err_msg)
            return

        tool_defs, schema_map = build_tool_registry(mcp_tools)
        history_rows = repo.list_recent_messages(
            self.db, conversation_id=conversation.id, limit=self.settings.max_history_messages
        )
        # Release pooled DB connection before external preference lookup and LLM streaming.
        repo.release_idle_transaction(self.db)
        # Retrieve concise, user-isolated preference memory hints (graceful no-op on failure).
        pref_context_str = "none"
        if self.settings.preference_memory_enabled and raw_jwt:
            hints = await self.preference_store.get_hints(
                str(user.user_id), raw_jwt=raw_jwt, user_message=user_message
            )
            pref_list = hints.get("preferences") if isinstance(hints, dict) else None
            if isinstance(pref_list, list) and pref_list:
                pref_context_str = format_preferences_for_prompt(pref_list)

        llm_messages: list[ChatMessage] = [
            ChatMessage(
                role="system",
                content=build_system_prompt(
                    user,
                    conversation_state=conversation.state,
                    response_language=response_language,
                    context_json=conversation.context_json,
                    explicit_max_total_inr=active_max_total_inr,
                    preference_context=pref_context_str,
                ),
            )
        ]
        for row in history_rows:
            if row.role in {"user", "assistant"}:
                llm_messages.append(ChatMessage(role=row.role, content=row.content))

        for _iteration in range(self.settings.max_agent_iterations):
            pending_tool_calls: list[ToolCall] = []
            turn_text_parts: list[str] = []
            repo.release_idle_transaction(self.db)

            try:
                async for ev in self.llm.stream_chat(
                    messages=llm_messages,
                    tools=tool_defs,
                    temperature=self.settings.llm_temperature,
                    max_tokens=self.settings.llm_max_tokens,
                ):
                    if isinstance(ev, LLMTextDelta):
                        turn_text_parts.append(ev.text)
                        assistant_chunks.append(ev.text)
                        yield make_sse_event("message.delta", {"content": scrub_text(ev.text)})
                    elif isinstance(ev, LLMToolCallReady):
                        pending_tool_calls.append(ev.tool_call)
                    elif isinstance(ev, LLMUsageUpdate):
                        if ev.usage.input_tokens is not None:
                            total_input_tokens = (total_input_tokens or 0) + ev.usage.input_tokens
                        if ev.usage.output_tokens is not None:
                            total_output_tokens = (total_output_tokens or 0) + ev.usage.output_tokens
            except LLMProviderError as exc:
                friendly = exc.message
                yield make_sse_event("error", {"code": exc.code, "message": friendly})
                if not assistant_chunks:
                    yield make_sse_event("message.delta", {"content": friendly})
                    assistant_chunks.append(friendly)
                yield _finish_assistant("".join(assistant_chunks), metadata={"llm_error": exc.code})
                return

            if not pending_tool_calls:
                break

            llm_messages.append(
                ChatMessage(
                    role="assistant",
                    content="".join(turn_text_parts) or None,
                    tool_calls=pending_tool_calls,
                )
            )

            for tc in pending_tool_calls:
                if tool_call_count >= self.settings.max_tool_calls_per_turn:
                    msg = "Reached the tool-call limit for this turn."
                    llm_messages.append(
                        ChatMessage(role="tool", tool_call_id=tc.id, name=tc.name, content=msg)
                    )
                    continue

                tool_call_count += 1
                try:
                    raw_args = json.loads(tc.arguments_json) if tc.arguments_json else {}
                    if not isinstance(raw_args, dict):
                        raise ValueError("Arguments must be a JSON object.")
                except Exception:
                    repo.record_tool_event(
                        self.db,
                        conversation_id=conversation.id,
                        message_id=user_msg_row.id,
                        tool_name=tc.name,
                        input_summary={},
                        output_summary={"error_code": "INVALID_TOOL_ARGUMENTS"},
                        execution_status="failed",
                        execution_time_ms=0,
                    )
                    yield make_sse_event("tool.failed", {"tool": tc.name, "status": "failed", "error": "Invalid arguments."})
                    llm_messages.append(
                        ChatMessage(
                            role="tool",
                            tool_call_id=tc.id,
                            name=tc.name,
                            content="Error: Tool arguments must be valid JSON matching the schema.",
                        )
                    )
                    continue

                # HARD SECURITY GATE: LLM can NEVER execute place_order directly!
                if tc.name == "place_order":
                    repo.record_tool_event(
                        self.db,
                        conversation_id=conversation.id,
                        message_id=user_msg_row.id,
                        tool_name="place_order",
                        input_summary=sanitize_args_summary(tc.name, raw_args),
                        output_summary={"blocked": True, "reason": "CONFIRMATION_GATE_REQUIRED"},
                        execution_status="blocked",
                        execution_time_ms=0,
                    )
                    yield make_sse_event(
                        "tool.failed",
                        {
                            "tool": "place_order",
                            "status": "blocked",
                            "error": "Blocked by deterministic confirmation gate.",
                        },
                    )
                    llm_messages.append(
                        ChatMessage(
                            role="tool",
                            tool_call_id=tc.id,
                            name=tc.name,
                            content=(
                                "BLOCKED BY BACKEND CONFIRMATION GATE: You cannot call place_order directly. "
                                "Show the order preview to the user and ask them to reply explicitly to confirm."
                            ),
                        )
                    )
                    continue

                valid, val_err, clean_args = validate_tool_arguments(tc.name, raw_args, schema_map)
                if not valid:
                    yield make_sse_event("tool.failed", {"tool": tc.name, "status": "failed", "error": val_err})
                    llm_messages.append(
                        ChatMessage(role="tool", tool_call_id=tc.id, name=tc.name, content=f"Error: {val_err}")
                    )
                    continue

                # Snapshot cart quantities before add_to_cart when enforcing an explicit per-message total cap
                # so an over-budget addition (including delivery + service fees) can be reverted cleanly.
                prev_dish_qty = 0
                if tc.name == "add_to_cart" and active_max_total_inr is not None:
                    try:
                        pre_cart, _ = await execute_mcp_tool(
                            mcp_client,
                            tool_name="view_cart",
                            arguments={},
                            timeout_seconds=self.settings.tool_timeout_seconds,
                        )
                        if not pre_cart.is_error:
                            target_did = str(clean_args.get("dish_id", ""))
                            for it in pre_cart.payload.get("items") or []:
                                if isinstance(it, dict) and str(it.get("dish_id", "")) == target_did:
                                    prev_dish_qty = int(it.get("quantity", 0))
                                    break
                    except McpClientError:
                        prev_dish_qty = 0

                yield make_sse_event("tool.started", {"tool": tc.name, "status": "running"})
                repo.release_idle_transaction(self.db)
                try:
                    result, dt = await execute_mcp_tool(
                        mcp_client,
                        tool_name=tc.name,
                        arguments=clean_args,
                        timeout_seconds=self.settings.tool_timeout_seconds,
                    )
                except McpClientError as exc:
                    repo.record_tool_event(
                        self.db,
                        conversation_id=conversation.id,
                        message_id=user_msg_row.id,
                        tool_name=tc.name,
                        input_summary=sanitize_args_summary(tc.name, clean_args),
                        output_summary={"error_code": exc.code, "message": exc.message},
                        execution_status="failed",
                        execution_time_ms=0,
                    )
                    yield make_sse_event("tool.failed", {"tool": tc.name, "status": "failed", "error": exc.message})
                    llm_messages.append(
                        ChatMessage(role="tool", tool_call_id=tc.id, name=tc.name, content=f"Error ({exc.code}): {exc.message}")
                    )
                    continue

                # HARD BUDGET GUARDRAIL: Enforce user's explicit per-message total budget
                # INCLUDING delivery_fee_inr and service_fee_inr (never rely on LLM math alone).
                replaced_note = ""
                if (
                    not result.is_error
                    and active_max_total_inr is not None
                    and tc.name in {"add_to_cart", "preview_order"}
                ):
                    raw_final = result.payload.get("final_total_inr")
                    # When substituting an existing cart line, evaluate the projected total
                    # after removing the item being replaced (not both items stacked temporarily).
                    pending_replace_offset = 0
                    if (
                        tc.name == "add_to_cart"
                        and replace_target_item is not None
                        and str(replace_target_item.get("dish_id", "")) != str(clean_args.get("dish_id", ""))
                    ):
                        pending_replace_offset = int(replace_target_item.get("item_total_inr") or 0)
                    projected_total = (
                        int(raw_final) - pending_replace_offset
                        if isinstance(raw_final, (int, float))
                        else None
                    )
                    if projected_total is not None and projected_total > active_max_total_inr:
                        final_total_val = projected_total
                        subtotal_val = max(0, int(result.payload.get("subtotal_inr") or 0) - pending_replace_offset)
                        delivery_val = int(result.payload.get("delivery_fee_inr") or 0)
                        service_val = int(result.payload.get("service_fee_inr") or 0)
                        max_sub = max(0, active_max_total_inr - delivery_val - service_val)
                        reverted = False
                        if tc.name == "add_to_cart":
                            target_did = str(clean_args.get("dish_id", ""))
                            added_item_id: str | None = None
                            for it in result.payload.get("items") or []:
                                if isinstance(it, dict) and str(it.get("dish_id", "")) == target_did:
                                    added_item_id = str(it.get("cart_item_id", "")) or None
                                    break
                            if added_item_id:
                                try:
                                    rev_res = (
                                        await mcp_client.remove_cart_item(added_item_id)
                                        if prev_dish_qty <= 0
                                        else await mcp_client.update_cart_item(added_item_id, prev_dish_qty)
                                    )
                                    reverted = not rev_res.is_error
                                except McpClientError:
                                    reverted = False
                        else:
                            repo.invalidate_pending_actions(
                                self.db, user_id=user.user_id, conversation_id=conversation.id
                            )
                            repo.update_conversation_state(
                                self.db, conversation, state=ConversationState.IDLE
                            )
                            reverted = True
                        block_msg = (
                            f"Total ₹{final_total_val} (subtotal ₹{subtotal_val} + delivery ₹{delivery_val}"
                            f"{f' + service ₹{service_val}' if service_val else ''}) exceeds your "
                            f"explicit budget of ₹{active_max_total_inr}. "
                            f"Maximum dish subtotal to stay within ₹{active_max_total_inr} including fees is ₹{max_sub}."
                        )
                        repo.record_tool_event(
                            self.db,
                            conversation_id=conversation.id,
                            message_id=user_msg_row.id,
                            tool_name=tc.name,
                            input_summary=sanitize_args_summary(tc.name, clean_args),
                            output_summary={
                                "error_code": "EXPLICIT_BUDGET_EXCEEDED",
                                "reason": "EXPLICIT_BUDGET_EXCEEDED",
                                "final_total_inr": final_total_val,
                                "max_total_inr": active_max_total_inr,
                                "delivery_fee_inr": delivery_val,
                                "service_fee_inr": service_val,
                                "reverted": reverted,
                            },
                            execution_status="blocked",
                            execution_time_ms=dt,
                        )
                        yield make_sse_event(
                            "tool.failed",
                            {
                                "tool": tc.name,
                                "status": "blocked",
                                "error": block_msg,
                            },
                        )
                        if tc.name == "preview_order":
                            yield make_sse_event(
                                "clarification.required",
                                {"question": block_msg, "reason": "explicit_budget_exceeded"},
                            )
                        llm_messages.append(
                            ChatMessage(
                                role="tool",
                                tool_call_id=tc.id,
                                name=tc.name,
                                content=(
                                    f"BLOCKED BY BUDGET GUARDRAIL: {block_msg} "
                                    f"{'The over-budget addition was reverted from the cart. ' if tc.name == 'add_to_cart' and reverted else ''}"
                                    "Pick a cheaper dish with price <= ₹"
                                    f"{max_sub} so final_total_inr <= ₹{active_max_total_inr}, or tell the user clearly and ask before exceeding ₹{active_max_total_inr}."
                                ),
                            )
                        )
                        continue

                # Complete substitution by removing the replaced cart item only after the new
                # add_to_cart succeeded and passed dietary, allergen, and budget checks.
                if (
                    not result.is_error
                    and tc.name == "add_to_cart"
                    and replace_target_item is not None
                    and str(replace_target_item.get("dish_id", "")) != str(clean_args.get("dish_id", ""))
                    and replace_target_item.get("cart_item_id")
                ):
                    try:
                        rm_res = await mcp_client.remove_cart_item(str(replace_target_item["cart_item_id"]))
                        if not rm_res.is_error:
                            replaced_note = f" (Replaced {replace_target_item.get('dish_name', 'previous item')}.)"
                            replace_target_item = None
                            refreshed_cart, _ = await execute_mcp_tool(
                                mcp_client,
                                tool_name="view_cart",
                                arguments={},
                                timeout_seconds=self.settings.tool_timeout_seconds,
                            )
                            if not refreshed_cart.is_error:
                                result = refreshed_cart
                    except McpClientError:
                        replaced_note = ""

                summary_text, out_meta = summarize_tool_output(tc.name, result)
                if replaced_note:
                    summary_text = f"{summary_text}{replaced_note}"
                repo.record_tool_event(
                    self.db,
                    conversation_id=conversation.id,
                    message_id=user_msg_row.id,
                    tool_name=tc.name,
                    input_summary=sanitize_args_summary(tc.name, clean_args),
                    output_summary=out_meta,
                    execution_status="failed" if result.is_error else "success",
                    execution_time_ms=dt,
                )

                if result.is_error:
                    yield make_sse_event("tool.failed", {"tool": tc.name, "status": "failed", "error": summary_text})
                    llm_messages.append(
                        ChatMessage(
                            role="tool",
                            tool_call_id=tc.id,
                            name=tc.name,
                            content=wrap_untrusted_tool_output(tc.name, result.payload),
                        )
                    )
                    continue

                yield make_sse_event(
                    "tool.completed",
                    {"tool": tc.name, "status": "success", "result_summary": summary_text},
                )
                turn_tool_results.append((tc.name, result.payload))

                # Update structured conversation context for natural follow-up references.
                updated_ctx = update_context_from_tool_result(
                    conversation.context_json, tc.name, result.payload
                )
                if updated_ctx != (conversation.context_json or {}):
                    repo.update_conversation_state(
                        self.db, conversation, state=conversation.state, context_updates=updated_ctx
                    )

                conf_ref: str | None = None
                if tc.name == "add_to_cart":
                    repo.invalidate_pending_actions(
                        self.db, user_id=user.user_id, conversation_id=conversation.id
                    )
                    repo.update_conversation_state(self.db, conversation, state=ConversationState.IDLE)

                elif tc.name == "preview_order":
                    raw_conf_id = str(result.payload.get("confirmation_id", ""))
                    if raw_conf_id:
                        req_budget = bool(result.payload.get("requires_budget_override"))
                        req_hv = bool(result.payload.get("requires_high_value_confirm"))
                        next_state = initial_preview_state(
                            requires_budget_override=req_budget,
                            requires_high_value_confirm=req_hv,
                        )
                        safe_preview = strip_sensitive_fields(result.payload)
                        saved = save_encrypted_preview(
                            self.db,
                            self.cipher,
                            conversation=conversation,
                            user_id=user.user_id,
                            raw_confirmation_id=raw_conf_id,
                            approval_state=next_state,
                            preview_summary=safe_preview,
                            expires_at=_parse_iso_dt(str(result.payload["expires_at"])),
                        )
                        conf_ref = saved.confirmation_reference
                        yield make_sse_event(
                            "order.preview",
                            {**safe_preview, "confirmation_reference": conf_ref},
                        )
                        if next_state == ConversationState.AWAITING_BUDGET_APPROVAL:
                            yield make_sse_event(
                                "approval.required",
                                {
                                    "type": "budget_override",
                                    "confirmation_reference": conf_ref,
                                    "saved_default_budget_inr": safe_preview.get("saved_default_budget_inr"),
                                    "budget_excess_inr": safe_preview.get("budget_excess_inr"),
                                    "final_total_inr": safe_preview.get("final_total_inr"),
                                },
                            )
                        elif next_state == ConversationState.AWAITING_HIGH_VALUE_APPROVAL:
                            yield make_sse_event(
                                "approval.required",
                                {
                                    "type": "high_value",
                                    "confirmation_reference": conf_ref,
                                    "final_total_inr": safe_preview.get("final_total_inr"),
                                    "threshold_inr": safe_preview.get("high_value_threshold_inr", 2000),
                                },
                            )
                        else:
                            yield make_sse_event(
                                "order.confirmation.required",
                                {
                                    "confirmation_reference": conf_ref,
                                    "final_total_inr": safe_preview.get("final_total_inr"),
                                },
                            )

                elif tc.name == "cancel_order":
                    repo.update_conversation_state(
                        self.db, conversation, state=ConversationState.ORDER_CANCELLED
                    )
                    yield make_sse_event("order.cancelled", strip_sensitive_fields(result.payload))

                llm_messages.append(
                    ChatMessage(
                        role="tool",
                        tool_call_id=tc.id,
                        name=tc.name,
                        content=wrap_untrusted_tool_output(
                            tc.name, result.payload, confirmation_reference=conf_ref
                        ),
                    )
                )

        final_text = "".join(assistant_chunks).strip()
        if not final_text:
            final_text = "I completed the requested checks. Let me know how you'd like to proceed."
            yield make_sse_event("message.delta", {"content": final_text})

        yield _finish_assistant(final_text)
