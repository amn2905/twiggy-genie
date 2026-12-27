"""Collaborative group order API routes with scoped member tokens & SSE updates."""

from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass

import anyio
from fastapi import APIRouter, Depends, Header, Request, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import _authenticate_jwt, _extract_cookie_jwt_with_csrf, get_current_jwt_user, get_db
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import GROUP_MEMBER_PREFIX, MCP_TOKEN_PREFIX
from app.database.session import get_session_factory
from app.models.group import GroupOrder, GroupOrderMember
from app.models.user import User
from app.schemas.checkout import ApprovalResponse, OrderPreviewResponse
from app.schemas.group import (
    GroupCheckoutConfirmRequest,
    GroupCheckoutPreviewRequest,
    GroupCreatedResponse,
    GroupCreateRequest,
    GroupInviteCreateRequest,
    GroupInviteIssuedResponse,
    GroupInviteMetadata,
    GroupInvitePreviewRequest,
    GroupInvitePreviewResponse,
    GroupItemAddRequest,
    GroupItemUpdateRequest,
    GroupJoinedResponse,
    GroupJoinRequest,
    GroupOrderDetailResponse,
    GroupSummaryListItem,
)
from app.schemas.order import OrderDetailResponse
from app.services import group_service
from app.services.order_service import serialize_order_detail

router = APIRouter(prefix="/api/groups", tags=["groups"])
_opt_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class GroupActorCredentials:
    user: User | None
    raw_member_token: str | None


def _get_group_actor_credentials(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_opt_bearer),
    x_group_member_token: str | None = Header(default=None, alias="X-Group-Member-Token"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GroupActorCredentials:
    member_tok = x_group_member_token.strip() if x_group_member_token and x_group_member_token.strip() else None
    user: User | None = None
    if credentials is not None and credentials.scheme.lower() == "bearer":
        raw = credentials.credentials.strip()
        if raw.startswith(GROUP_MEMBER_PREFIX):
            member_tok = member_tok or raw
        elif raw.startswith(MCP_TOKEN_PREFIX):
            raise AppError(
                "Group endpoints require a session JWT or scoped group member token.",
                code="INVALID_TOKEN_SCOPE",
                status_code=403,
            )
        else:
            user = _authenticate_jwt(raw, db, settings).user
    elif not member_tok:
        cookie_jwt = _extract_cookie_jwt_with_csrf(request, settings)
        if cookie_jwt:
            user = _authenticate_jwt(cookie_jwt, db, settings).user
    return GroupActorCredentials(user=user, raw_member_token=member_tok)


def _get_optional_jwt_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_opt_bearer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User | None:
    if credentials is not None and credentials.scheme.lower() == "bearer":
        raw = credentials.credentials.strip()
        if raw.startswith(GROUP_MEMBER_PREFIX) or raw.startswith(MCP_TOKEN_PREFIX):
            return None
        return _authenticate_jwt(raw, db, settings).user
    cookie_jwt = _extract_cookie_jwt_with_csrf(request, settings)
    if cookie_jwt:
        return _authenticate_jwt(cookie_jwt, db, settings).user
    return None


@router.post("", response_model=GroupCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_group(
    payload: GroupCreateRequest,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GroupCreatedResponse:
    detail, raw_invite, invite_meta = group_service.create_group_order(db, user, payload, settings)
    return GroupCreatedResponse(group=detail, invite_token=raw_invite, invite=invite_meta)


@router.get("", response_model=list[GroupSummaryListItem], status_code=status.HTTP_200_OK)
def list_groups(
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
) -> list[GroupSummaryListItem]:
    return group_service.list_user_groups(db, user)


@router.post("/{group_ref}/invite-preview", response_model=GroupInvitePreviewResponse, status_code=status.HTTP_200_OK)
def preview_invite(
    group_ref: str,
    payload: GroupInvitePreviewRequest,
    db: Session = Depends(get_db),
) -> GroupInvitePreviewResponse:
    """Preview group details from an invite token (POST body keeps token out of URL logs)."""
    return group_service.preview_group_invite(db, group_ref, payload.invite_token)


@router.get("/{group_ref}", response_model=GroupOrderDetailResponse, status_code=status.HTTP_200_OK)
def get_group(
    group_ref: str,
    actor: GroupActorCredentials = Depends(_get_group_actor_credentials),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GroupOrderDetailResponse:
    return group_service.get_group_detail_for_actor(
        db, group_ref, user=actor.user, raw_member_token=actor.raw_member_token, settings=settings
    )


@router.post("/{group_ref}/invite", response_model=GroupInviteIssuedResponse, status_code=status.HTTP_201_CREATED)
def rotate_invite(
    group_ref: str,
    payload: GroupInviteCreateRequest,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
) -> GroupInviteIssuedResponse:
    raw_invite, invite_meta = group_service.create_group_invite(db, group_ref, user, payload)
    return GroupInviteIssuedResponse(invite_token=raw_invite, invite=invite_meta)


@router.delete("/{group_ref}/invite/{invite_id}", response_model=GroupInviteMetadata, status_code=status.HTTP_200_OK)
def revoke_invite(
    group_ref: str,
    invite_id: uuid.UUID,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
) -> GroupInviteMetadata:
    return group_service.revoke_group_invite(db, group_ref, user, invite_id)


@router.post("/{group_ref}/join", response_model=GroupJoinedResponse, status_code=status.HTTP_201_CREATED)
def join_group(
    group_ref: str,
    payload: GroupJoinRequest,
    user: User | None = Depends(_get_optional_jwt_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GroupJoinedResponse:
    detail, member, raw_member_tok = group_service.join_group_order(
        db, group_ref, payload, user=user, settings=settings
    )
    return GroupJoinedResponse(
        group=detail,
        member_id=member.id,
        role=member.role,  # type: ignore[arg-type]
        member_token=raw_member_tok,
    )


@router.delete("/{group_ref}/members/{member_id}", response_model=GroupOrderDetailResponse, status_code=status.HTTP_200_OK)
def remove_member(
    group_ref: str,
    member_id: uuid.UUID,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GroupOrderDetailResponse:
    return group_service.remove_group_member(db, group_ref, user, member_id, settings)


@router.post("/{group_ref}/items", response_model=GroupOrderDetailResponse, status_code=status.HTTP_201_CREATED)
def add_item(
    group_ref: str,
    payload: GroupItemAddRequest,
    actor: GroupActorCredentials = Depends(_get_group_actor_credentials),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GroupOrderDetailResponse:
    return group_service.add_group_item(
        db, group_ref, payload, user=actor.user, raw_member_token=actor.raw_member_token, settings=settings
    )


@router.patch("/{group_ref}/items/{item_id}", response_model=GroupOrderDetailResponse, status_code=status.HTTP_200_OK)
def update_item(
    group_ref: str,
    item_id: uuid.UUID,
    payload: GroupItemUpdateRequest,
    actor: GroupActorCredentials = Depends(_get_group_actor_credentials),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GroupOrderDetailResponse:
    return group_service.update_group_item(
        db,
        group_ref,
        item_id,
        payload.quantity,
        user=actor.user,
        raw_member_token=actor.raw_member_token,
        settings=settings,
    )


@router.delete("/{group_ref}/items/{item_id}", response_model=GroupOrderDetailResponse, status_code=status.HTTP_200_OK)
def delete_item(
    group_ref: str,
    item_id: uuid.UUID,
    actor: GroupActorCredentials = Depends(_get_group_actor_credentials),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GroupOrderDetailResponse:
    return group_service.delete_group_item(
        db, group_ref, item_id, user=actor.user, raw_member_token=actor.raw_member_token, settings=settings
    )


@router.post("/{group_ref}/lock", response_model=GroupOrderDetailResponse, status_code=status.HTTP_200_OK)
def lock_group(
    group_ref: str,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GroupOrderDetailResponse:
    return group_service.lock_group_order(db, group_ref, user, settings)


@router.post("/{group_ref}/cancel", response_model=GroupOrderDetailResponse, status_code=status.HTTP_200_OK)
def cancel_group(
    group_ref: str,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GroupOrderDetailResponse:
    return group_service.cancel_group_order(db, group_ref, user, settings)


@router.post("/{group_ref}/checkout/preview", response_model=OrderPreviewResponse, status_code=status.HTTP_200_OK)
def checkout_preview(
    group_ref: str,
    payload: GroupCheckoutPreviewRequest | None = None,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrderPreviewResponse:
    return group_service.preview_group_checkout(
        db,
        group_ref,
        user,
        settings,
        delivery_address=payload.delivery_address if payload else None,
    )


@router.post("/{group_ref}/checkout/approve-budget-override", response_model=ApprovalResponse, status_code=status.HTTP_200_OK)
def checkout_approve_budget(
    group_ref: str,
    payload: GroupCheckoutConfirmRequest,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApprovalResponse:
    return group_service.approve_group_budget(db, group_ref, user, payload.confirmation_id, settings)


@router.post("/{group_ref}/checkout/approve-high-value", response_model=ApprovalResponse, status_code=status.HTTP_200_OK)
def checkout_approve_high_value(
    group_ref: str,
    payload: GroupCheckoutConfirmRequest,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApprovalResponse:
    return group_service.approve_group_high_value(db, group_ref, user, payload.confirmation_id, settings)


@router.post("/{group_ref}/checkout/confirm", response_model=OrderDetailResponse, status_code=status.HTTP_201_CREATED)
def checkout_confirm(
    group_ref: str,
    payload: GroupCheckoutConfirmRequest,
    user: User = Depends(get_current_jwt_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrderDetailResponse:
    order = group_service.confirm_group_checkout(db, group_ref, user, payload.confirmation_id, settings)
    return serialize_order_detail(order)


@router.get("/{group_ref}/events")
async def stream_group_events(
    group_ref: str,
    request: Request,
    actor: GroupActorCredentials = Depends(_get_group_actor_credentials),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Lightweight SSE stream notifying participants when the shared cart updates."""
    group, member = group_service.resolve_group_actor(
        db, group_ref, user=actor.user, raw_member_token=actor.raw_member_token
    )
    gid = group.id
    member_id = member.id
    member_token_hash = member.access_token_hash
    session_factory = get_session_factory()
    # Release pooled DB connection before entering the long-lived SSE stream.
    db.close()

    def _poll_group_state() -> tuple[bool, str | None, str | None]:
        with session_factory() as poll_db:
            member_row = poll_db.execute(
                select(GroupOrderMember.id, GroupOrderMember.access_token_hash).where(
                    GroupOrderMember.id == member_id,
                    GroupOrderMember.group_order_id == gid,
                )
            ).first()
            if member_row is None or member_row[1] != member_token_hash:
                return False, None, None
            row = poll_db.execute(
                select(GroupOrder.status, GroupOrder.updated_at).where(GroupOrder.id == gid)
            ).first()
            if row is None:
                return True, None, None
            return True, str(row[0]), row[1].isoformat()

    async def event_gen():
        last_marker: str | None = None
        for _tick in range(180):  # ~6 min max per connection; EventSource/fetch reconnects cleanly.
            if await request.is_disconnected():
                break
            member_valid, status_val, updated_iso = await anyio.to_thread.run_sync(_poll_group_state)
            if not member_valid:
                yield 'event: group.revoked\ndata: {"reason":"membership_removed"}\n\n'
                break
            if status_val is None or updated_iso is None:
                break
            marker = f"{status_val}:{updated_iso}"
            if marker != last_marker:
                last_marker = marker
                payload = json.dumps({"status": status_val, "updated_at": updated_iso})
                yield f"event: group.updated\ndata: {payload}\n\n"
                if status_val in {"CANCELLED", "EXPIRED"}:
                    break
            else:
                yield ": keepalive\n\n"
            await asyncio.sleep(2.0)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
