"""Authoritative collaborative group ordering service with zero-trust per-member guardrails."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import (
    generate_confirmation_id,
    generate_group_invite_token,
    generate_group_member_token,
    generate_group_public_id,
    sha256_hex,
)
from app.models.catalog import Dish, Restaurant
from app.models.group import (
    GroupOrder,
    GroupOrderInvite,
    GroupOrderItem,
    GroupOrderMember,
)
from app.models.order import Order, OrderConfirmation, OrderItem, OrderStatusHistory
from app.services.order_events import (
    order_event_broker,
    record_order_event_in_tx,
    serialize_order_event,
)
from app.models.user import User, UserProfile
from app.schemas.checkout import ApprovalResponse, OrderPreviewResponse, PreviewItemSummary, ValidationSummary
from app.schemas.group import (
    GroupCreateRequest,
    GroupInviteCreateRequest,
    GroupInviteMetadata,
    GroupInvitePreviewResponse,
    GroupItemAddRequest,
    GroupJoinRequest,
    GroupMemberItemResponse,
    GroupMemberSummary,
    GroupOrderDetailResponse,
    GroupPricingBreakdown,
    GroupSummaryListItem,
)
from app.services.catalog_service import to_restaurant_summary
from app.services.guardrails import (
    calculate_pricing,
    compute_cart_fingerprint,
    evaluate_budget_and_high_value,
    validate_dish_for_user,
    validate_restaurant_open,
)
from app.utils.eta import estimate_delivery_eta
from app.utils.text import sanitize_untrusted_text


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _member_pseudo_profile(member: GroupOrderMember) -> UserProfile:
    """Build an in-memory profile carrying strictly this member's diet and allergens."""
    return UserProfile(diet=member.diet, allergens=list(member.allergens or []))


def _resolve_group_stmt(group_ref: str):
    cleaned = group_ref.strip()
    try:
        gid = uuid.UUID(cleaned)
        return select(GroupOrder).where(GroupOrder.id == gid)
    except ValueError:
        return select(GroupOrder).where(GroupOrder.public_id == cleaned)


def _load_group(session: Session, group_ref: str, *, for_update: bool = False) -> GroupOrder:
    stmt = _resolve_group_stmt(group_ref)
    if for_update:
        stmt = stmt.with_for_update()
    else:
        stmt = stmt.options(
            joinedload(GroupOrder.restaurant),
            joinedload(GroupOrder.members).joinedload(GroupOrderMember.items).joinedload(GroupOrderItem.dish),
            joinedload(GroupOrder.invites),
            joinedload(GroupOrder.placed_order),
        )
    group = session.execute(stmt).unique().scalar_one_or_none()
    if group is None:
        raise AppError("Group order not found.", code="GROUP_NOT_FOUND", status_code=404)
    return group


def _check_deadline_and_expire(session: Session, group: GroupOrder, now: datetime) -> None:
    if group.status == "OPEN" and group.ordering_deadline is not None and group.ordering_deadline <= now:
        group.status = "EXPIRED"
        session.commit()
        raise AppError(
            "This group order's ordering deadline has passed.",
            code="GROUP_EXPIRED",
            status_code=409,
        )


def resolve_group_actor(
    session: Session,
    group_ref: str,
    *,
    user: User | None,
    raw_member_token: str | None,
    for_update: bool = False,
) -> tuple[GroupOrder, GroupOrderMember]:
    """Authenticate actor as host/member via JWT OR scoped guest/member bearer token."""
    group = _load_group(session, group_ref, for_update=for_update)

    if raw_member_token and raw_member_token.startswith("tg_grp_"):
        tok_hash = sha256_hex(raw_member_token.strip())
        member = session.execute(
            select(GroupOrderMember).where(
                GroupOrderMember.group_order_id == group.id,
                GroupOrderMember.access_token_hash == tok_hash,
            )
        ).scalar_one_or_none()
        if member is None:
            raise AppError(
                "Invalid group member credential for this group order.",
                code="GROUP_ACCESS_DENIED",
                status_code=403,
            )
        return group, member

    if user is not None:
        member = session.execute(
            select(GroupOrderMember).where(
                GroupOrderMember.group_order_id == group.id,
                GroupOrderMember.user_id == user.id,
            )
        ).scalar_one_or_none()
        if member is not None:
            return group, member
        if group.host_user_id == user.id:
            # Should always have a HOST member row; fail safe.
            raise AppError("Host membership record missing.", code="GROUP_ACCESS_DENIED", status_code=403)

    raise AppError(
        "You do not have permission to access this group order.",
        code="GROUP_ACCESS_DENIED",
        status_code=403 if (user is not None or raw_member_token) else 401,
    )


def _require_host(group: GroupOrder, user: User | None) -> User:
    if user is None:
        raise AppError("Host authentication required.", code="AUTHENTICATION_REQUIRED", status_code=401)
    if group.host_user_id != user.id:
        raise AppError(
            "Only the group organizer can perform this action.",
            code="HOST_ONLY_ACTION",
            status_code=403,
        )
    return user


def _build_group_detail(
    session: Session,
    group_id: uuid.UUID,
    *,
    actor_member_id: uuid.UUID | None,
    is_host: bool,
    host_default_budget: int | None,
    settings: Settings,
) -> GroupOrderDetailResponse:
    group = session.execute(
        select(GroupOrder)
        .options(
            joinedload(GroupOrder.restaurant),
            joinedload(GroupOrder.members).joinedload(GroupOrderMember.items).joinedload(GroupOrderItem.dish),
            joinedload(GroupOrder.invites),
            joinedload(GroupOrder.placed_order),
        )
        .where(GroupOrder.id == group_id)
    ).unique().scalar_one()

    members_out: list[GroupMemberSummary] = []
    group_subtotal = 0
    for mem in sorted(group.members, key=lambda m: (0 if m.role == "HOST" else 1, m.joined_at)):
        items_out: list[GroupMemberItemResponse] = []
        mem_sub = 0
        for it in sorted(mem.items, key=lambda i: i.created_at):
            live_price = it.dish.price
            lt = live_price * it.quantity
            mem_sub += lt
            items_out.append(
                GroupMemberItemResponse(
                    id=it.id,
                    member_id=mem.id,
                    dish_id=it.dish_id,
                    dish_name=it.dish.name,
                    veg_type=it.dish.veg_type,
                    jain_friendly=it.dish.jain_friendly,
                    allergens=list(it.dish.allergens) if isinstance(it.dish.allergens, list) else None,
                    quantity=it.quantity,
                    unit_price=live_price,
                    line_total=lt,
                    is_available=it.dish.is_available,
                )
            )
        group_subtotal += mem_sub
        members_out.append(
            GroupMemberSummary(
                id=mem.id,
                display_name=mem.display_name,
                role=mem.role,  # type: ignore[arg-type]
                diet=mem.diet,  # type: ignore[arg-type]
                allergens=list(mem.allergens or []) if (is_host or mem.id == actor_member_id) else [],
                is_current_actor=(mem.id == actor_member_id),
                joined_at=mem.joined_at,
                items=items_out,
                subtotal=mem_sub,
            )
        )

    pricing = calculate_pricing(
        line_totals=[group_subtotal] if group_subtotal > 0 else [],
        delivery_fee_inr=settings.base_delivery_fee_inr,
        service_fee_inr=settings.service_fee_inr,
    )
    limits = [b for b in (group.group_budget_limit, host_default_budget if is_host else None) if b is not None]
    effective_limit = min(limits) if limits else None
    budget_eval = evaluate_budget_and_high_value(
        default_budget=effective_limit,
        total_amount=pricing.total_amount,
        high_value_threshold_inr=settings.high_value_order_threshold_inr,
    )

    invites_out = (
        [
            GroupInviteMetadata.model_validate(inv)
            for inv in sorted(group.invites, key=lambda x: x.created_at, reverse=True)
        ]
        if is_host
        else []
    )

    return GroupOrderDetailResponse(
        id=group.id,
        public_id=group.public_id,
        title=group.title,
        status=group.status,  # type: ignore[arg-type]
        restaurant=to_restaurant_summary(group.restaurant),
        participant_limit=group.participant_limit,
        ordering_deadline=group.ordering_deadline,
        invite_expires_at=group.invite_expires_at,
        locked_at=group.locked_at,
        placed_order_id=group.placed_order_id,
        placed_order_number=group.placed_order.order_number if group.placed_order else None,
        is_host=is_host,
        current_member_id=actor_member_id,
        members=members_out,
        pricing=GroupPricingBreakdown(
            subtotal=pricing.subtotal,
            delivery_fee=pricing.delivery_fee,
            service_fee=pricing.service_fee,
            total_amount=pricing.total_amount,
            group_budget_limit=group.group_budget_limit,
            host_default_budget=host_default_budget if is_host else None,
            budget_exceeded=budget_eval.requires_budget_override,
            budget_excess_inr=budget_eval.budget_excess_inr,
            requires_high_value_confirm=budget_eval.requires_high_value_confirm,
        ),
        invites=invites_out,
        created_at=group.created_at,
        updated_at=group.updated_at,
    )


def create_group_order(
    session: Session,
    host: User,
    payload: GroupCreateRequest,
    settings: Settings,
) -> tuple[GroupOrderDetailResponse, str, GroupInviteMetadata]:
    profile = host.profile
    if profile is None:
        raise AppError("User profile not found.", code="PROFILE_NOT_FOUND", status_code=404)

    rid = payload.restaurant_id.strip().upper()
    restaurant = session.get(Restaurant, rid)
    if restaurant is None:
        raise AppError(f"Restaurant '{rid}' not found.", code="RESTAURANT_NOT_FOUND", status_code=404)
    validate_restaurant_open(restaurant)

    now = _utc_now()
    ordering_deadline = (
        now + timedelta(minutes=payload.ordering_deadline_minutes)
        if payload.ordering_deadline_minutes is not None
        else None
    )
    invite_expires_at = now + timedelta(minutes=payload.invite_expires_minutes)
    raw_invite, invite_hash = generate_group_invite_token()

    group = GroupOrder(
        public_id=generate_group_public_id(),
        host_user_id=host.id,
        restaurant_id=restaurant.id,
        title=sanitize_untrusted_text(payload.title),
        status="OPEN",
        group_budget_limit=payload.group_budget_limit,
        participant_limit=payload.participant_limit,
        ordering_deadline=ordering_deadline,
        invite_expires_at=invite_expires_at,
    )
    session.add(group)
    session.flush()

    host_member = GroupOrderMember(
        group_order_id=group.id,
        user_id=host.id,
        display_name=sanitize_untrusted_text(host.name)[:80],
        diet=profile.diet,
        allergens=list(profile.allergens or []),
        role="HOST",
    )
    invite = GroupOrderInvite(
        group_order_id=group.id,
        invite_token_hash=invite_hash,
        expires_at=invite_expires_at,
        usage_limit=payload.invite_usage_limit,
        usage_count=0,
    )
    session.add_all([host_member, invite])
    session.commit()

    detail = _build_group_detail(
        session,
        group.id,
        actor_member_id=host_member.id,
        is_host=True,
        host_default_budget=profile.default_budget,
        settings=settings,
    )
    return detail, raw_invite, GroupInviteMetadata.model_validate(invite)


def list_user_groups(session: Session, user: User) -> list[GroupSummaryListItem]:
    member_gids = select(GroupOrderMember.group_order_id).where(GroupOrderMember.user_id == user.id)
    groups = list(
        session.execute(
            select(GroupOrder)
            .options(
                joinedload(GroupOrder.restaurant),
                joinedload(GroupOrder.members),
                joinedload(GroupOrder.items).joinedload(GroupOrderItem.dish),
            )
            .where((GroupOrder.host_user_id == user.id) | (GroupOrder.id.in_(member_gids)))
            .order_by(GroupOrder.updated_at.desc())
        )
        .unique()
        .scalars()
        .all()
    )
    return [
        GroupSummaryListItem(
            id=g.id,
            public_id=g.public_id,
            title=g.title,
            status=g.status,  # type: ignore[arg-type]
            restaurant_id=g.restaurant_id,
            restaurant_name=g.restaurant.name,
            member_count=len(g.members),
            participant_limit=g.participant_limit,
            subtotal=sum(it.dish.price * it.quantity for it in g.items),
            is_host=(g.host_user_id == user.id),
            ordering_deadline=g.ordering_deadline,
            placed_order_id=g.placed_order_id,
            updated_at=g.updated_at,
        )
        for g in groups
    ]


def get_group_detail_for_actor(
    session: Session,
    group_ref: str,
    *,
    user: User | None,
    raw_member_token: str | None,
    settings: Settings,
) -> GroupOrderDetailResponse:
    group, actor = resolve_group_actor(
        session, group_ref, user=user, raw_member_token=raw_member_token
    )
    is_host = bool(user is not None and group.host_user_id == user.id and actor.role == "HOST")
    host_budget = user.profile.default_budget if (is_host and user and user.profile) else None
    return _build_group_detail(
        session,
        group.id,
        actor_member_id=actor.id,
        is_host=is_host,
        host_default_budget=host_budget,
        settings=settings,
    )


def _validate_invite_row(
    session: Session, group_id: uuid.UUID, raw_invite_token: str, *, lock: bool = False
) -> GroupOrderInvite:
    if not raw_invite_token or not raw_invite_token.startswith("tg_inv_"):
        raise AppError("Invalid group invitation link.", code="INVITE_INVALID", status_code=403)
    inv_hash = sha256_hex(raw_invite_token.strip())
    stmt = select(GroupOrderInvite).where(
        GroupOrderInvite.group_order_id == group_id,
        GroupOrderInvite.invite_token_hash == inv_hash,
    )
    if lock:
        stmt = stmt.with_for_update()
    invite = session.execute(stmt).scalar_one_or_none()
    if invite is None:
        raise AppError("Invalid group invitation link.", code="INVITE_INVALID", status_code=403)
    if invite.revoked_at is not None:
        raise AppError("This invitation link has been revoked.", code="INVITE_REVOKED", status_code=403)
    if invite.expires_at <= _utc_now():
        raise AppError("This invitation link has expired.", code="INVITE_EXPIRED", status_code=403)
    if invite.usage_count >= invite.usage_limit:
        raise AppError("This invitation link has reached its usage limit.", code="INVITE_USAGE_LIMIT", status_code=409)
    return invite


def preview_group_invite(
    session: Session, group_ref: str, raw_invite_token: str
) -> GroupInvitePreviewResponse:
    group = _load_group(session, group_ref)
    invite = _validate_invite_row(session, group.id, raw_invite_token, lock=False)
    return GroupInvitePreviewResponse(
        public_id=group.public_id,
        title=group.title,
        status=group.status,  # type: ignore[arg-type]
        restaurant=to_restaurant_summary(group.restaurant),
        participant_count=len(group.members),
        participant_limit=group.participant_limit,
        ordering_deadline=group.ordering_deadline,
        invite_expires_at=invite.expires_at,
    )


def create_group_invite(
    session: Session,
    group_ref: str,
    host: User,
    payload: GroupInviteCreateRequest,
) -> tuple[str, GroupInviteMetadata]:
    group = _load_group(session, group_ref, for_update=True)
    _require_host(group, host)
    if group.status != "OPEN":
        raise AppError("Invites can only be created while the group order is OPEN.", code="GROUP_NOT_OPEN", status_code=409)
    now = _utc_now()
    expires_at = now + timedelta(minutes=payload.expires_minutes)
    raw_invite, inv_hash = generate_group_invite_token()
    invite = GroupOrderInvite(
        group_order_id=group.id,
        invite_token_hash=inv_hash,
        expires_at=expires_at,
        usage_limit=payload.usage_limit,
        usage_count=0,
    )
    group.invite_expires_at = expires_at
    session.add(invite)
    session.commit()
    session.refresh(invite)
    return raw_invite, GroupInviteMetadata.model_validate(invite)


def revoke_group_invite(
    session: Session, group_ref: str, host: User, invite_id: uuid.UUID
) -> GroupInviteMetadata:
    group = _load_group(session, group_ref, for_update=True)
    _require_host(group, host)
    invite = session.execute(
        select(GroupOrderInvite)
        .where(GroupOrderInvite.id == invite_id, GroupOrderInvite.group_order_id == group.id)
        .with_for_update()
    ).scalar_one_or_none()
    if invite is None:
        raise AppError("Invite not found.", code="INVITE_NOT_FOUND", status_code=404)
    if invite.revoked_at is None:
        invite.revoked_at = _utc_now()
        session.commit()
        session.refresh(invite)
    return GroupInviteMetadata.model_validate(invite)


def join_group_order(
    session: Session,
    group_ref: str,
    payload: GroupJoinRequest,
    *,
    user: User | None,
    settings: Settings,
) -> tuple[GroupOrderDetailResponse, GroupOrderMember, str | None]:
    group = _load_group(session, group_ref, for_update=True)
    now = _utc_now()
    _check_deadline_and_expire(session, group, now)
    if group.status != "OPEN":
        raise AppError("This group order is no longer accepting participants.", code="GROUP_NOT_OPEN", status_code=409)

    invite = _validate_invite_row(session, group.id, payload.invite_token, lock=True)

    # Return existing membership cleanly if this authenticated user already joined.
    if user is not None:
        existing = session.execute(
            select(GroupOrderMember).where(
                GroupOrderMember.group_order_id == group.id,
                GroupOrderMember.user_id == user.id,
            )
        ).scalar_one_or_none()
        if existing is not None:
            is_host = existing.role == "HOST"
            detail = _build_group_detail(
                session,
                group.id,
                actor_member_id=existing.id,
                is_host=is_host,
                host_default_budget=user.profile.default_budget if (is_host and user.profile) else None,
                settings=settings,
            )
            return detail, existing, None

    member_count = session.execute(
        select(func.count(GroupOrderMember.id)).where(GroupOrderMember.group_order_id == group.id)
    ).scalar_one()
    if int(member_count) >= group.participant_limit:
        raise AppError("This group order has reached its participant limit.", code="GROUP_FULL", status_code=409)

    if user is not None and user.profile is not None:
        _diet_strictness = {"nonveg": 0, "eggetarian": 1, "veg": 2, "jain": 3}
        display_name = sanitize_untrusted_text(payload.display_name or user.name)[:80]
        # Never allow an authenticated user's join payload to silently relax their saved profile guardrails.
        if payload.diet is not None and _diet_strictness.get(payload.diet, 0) >= _diet_strictness.get(user.profile.diet, 0):
            diet = payload.diet
        else:
            diet = user.profile.diet
        allergens = list(dict.fromkeys([*(user.profile.allergens or []), *(payload.allergens or [])]))
        role = "MEMBER"
        user_id = user.id
    else:
        if not payload.display_name or not payload.display_name.strip():
            raise AppError("Display name is required to join as a guest.", code="VALIDATION_ERROR", status_code=422)
        display_name = sanitize_untrusted_text(payload.display_name)[:80]
        diet = payload.diet or "veg"
        allergens = payload.allergens or []
        role = "GUEST"
        user_id = None

    raw_member_tok, tok_hash = generate_group_member_token()
    member = GroupOrderMember(
        group_order_id=group.id,
        user_id=user_id,
        display_name=display_name,
        diet=diet,
        allergens=allergens,
        role=role,
        access_token_hash=tok_hash,
    )
    invite.usage_count += 1
    group.updated_at = now
    session.add(member)
    session.commit()
    session.refresh(member)

    detail = _build_group_detail(
        session,
        group.id,
        actor_member_id=member.id,
        is_host=False,
        host_default_budget=None,
        settings=settings,
    )
    return detail, member, raw_member_tok


def remove_group_member(
    session: Session,
    group_ref: str,
    host: User,
    member_id: uuid.UUID,
    settings: Settings,
) -> GroupOrderDetailResponse:
    group = _load_group(session, group_ref, for_update=True)
    _require_host(group, host)
    if group.status != "OPEN":
        raise AppError("Members can only be removed while the group order is OPEN.", code="GROUP_NOT_OPEN", status_code=409)
    member = session.execute(
        select(GroupOrderMember).where(
            GroupOrderMember.id == member_id,
            GroupOrderMember.group_order_id == group.id,
        )
    ).scalar_one_or_none()
    if member is None:
        raise AppError("Group member not found.", code="MEMBER_NOT_FOUND", status_code=404)
    if member.role == "HOST":
        raise AppError("The organizer cannot remove themselves.", code="CANNOT_REMOVE_HOST", status_code=400)
    session.delete(member)
    group.updated_at = _utc_now()
    session.commit()
    return _build_group_detail(
        session,
        group.id,
        actor_member_id=session.execute(
            select(GroupOrderMember.id).where(
                GroupOrderMember.group_order_id == group.id,
                GroupOrderMember.role == "HOST",
            )
        ).scalar_one(),
        is_host=True,
        host_default_budget=host.profile.default_budget if host.profile else None,
        settings=settings,
    )


def add_group_item(
    session: Session,
    group_ref: str,
    payload: GroupItemAddRequest,
    *,
    user: User | None,
    raw_member_token: str | None,
    settings: Settings,
) -> GroupOrderDetailResponse:
    group, actor = resolve_group_actor(
        session, group_ref, user=user, raw_member_token=raw_member_token, for_update=True
    )
    now = _utc_now()
    _check_deadline_and_expire(session, group, now)
    if group.status != "OPEN":
        raise AppError("This group order is locked and no longer accepting items.", code="GROUP_NOT_OPEN", status_code=409)

    dish_id = payload.dish_id.strip().upper()
    restaurant = session.execute(
        select(Restaurant).where(Restaurant.id == group.restaurant_id).with_for_update()
    ).scalar_one()
    dish = session.execute(select(Dish).where(Dish.id == dish_id).with_for_update()).scalar_one_or_none()
    if dish is None:
        raise AppError(f"Dish '{dish_id}' not found.", code="DISH_NOT_FOUND", status_code=404)
    if dish.restaurant_id != group.restaurant_id:
        raise AppError(
            f"All items in this group order must come from '{restaurant.name}' ({restaurant.id}).",
            code="GROUP_RESTAURANT_CONFLICT",
            status_code=409,
        )

    # Validate strictly against THIS participant's independent diet & allergens!
    validate_dish_for_user(_member_pseudo_profile(actor), restaurant, dish)

    existing = session.execute(
        select(GroupOrderItem)
        .where(
            GroupOrderItem.group_order_id == group.id,
            GroupOrderItem.member_id == actor.id,
            GroupOrderItem.dish_id == dish.id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if existing is not None:
        new_qty = existing.quantity + payload.quantity
        if new_qty > 50:
            raise AppError("Maximum quantity per dish line is 50.", code="QUANTITY_LIMIT_EXCEEDED", status_code=422)
        existing.quantity = new_qty
        existing.unit_price_snapshot = dish.price
    else:
        session.add(
            GroupOrderItem(
                group_order_id=group.id,
                member_id=actor.id,
                dish_id=dish.id,
                quantity=payload.quantity,
                unit_price_snapshot=dish.price,
            )
        )
    group.updated_at = now
    session.commit()

    is_host = bool(user is not None and group.host_user_id == user.id and actor.role == "HOST")
    return _build_group_detail(
        session,
        group.id,
        actor_member_id=actor.id,
        is_host=is_host,
        host_default_budget=user.profile.default_budget if (is_host and user and user.profile) else None,
        settings=settings,
    )


def update_group_item(
    session: Session,
    group_ref: str,
    item_id: uuid.UUID,
    quantity: int,
    *,
    user: User | None,
    raw_member_token: str | None,
    settings: Settings,
) -> GroupOrderDetailResponse:
    group, actor = resolve_group_actor(
        session, group_ref, user=user, raw_member_token=raw_member_token, for_update=True
    )
    now = _utc_now()
    _check_deadline_and_expire(session, group, now)
    if group.status != "OPEN":
        raise AppError("This group order is locked and cannot be edited.", code="GROUP_NOT_OPEN", status_code=409)

    item = session.execute(
        select(GroupOrderItem)
        .where(GroupOrderItem.id == item_id, GroupOrderItem.group_order_id == group.id)
        .with_for_update()
    ).scalar_one_or_none()
    if item is None:
        raise AppError("Group order item not found.", code="ITEM_NOT_FOUND", status_code=404)
    if item.member_id != actor.id:
        raise AppError(
            "You can only modify your own items in this group order.",
            code="ITEM_OWNERSHIP_REQUIRED",
            status_code=403,
        )

    restaurant = session.get(Restaurant, group.restaurant_id)
    dish = session.get(Dish, item.dish_id)
    if restaurant is None or dish is None:
        raise AppError("Dish is no longer available.", code="DISH_NOT_FOUND", status_code=404)
    validate_dish_for_user(_member_pseudo_profile(actor), restaurant, dish)

    item.quantity = quantity
    item.unit_price_snapshot = dish.price
    group.updated_at = now
    session.commit()

    is_host = bool(user is not None and group.host_user_id == user.id and actor.role == "HOST")
    return _build_group_detail(
        session,
        group.id,
        actor_member_id=actor.id,
        is_host=is_host,
        host_default_budget=user.profile.default_budget if (is_host and user and user.profile) else None,
        settings=settings,
    )


def delete_group_item(
    session: Session,
    group_ref: str,
    item_id: uuid.UUID,
    *,
    user: User | None,
    raw_member_token: str | None,
    settings: Settings,
) -> GroupOrderDetailResponse:
    group, actor = resolve_group_actor(
        session, group_ref, user=user, raw_member_token=raw_member_token, for_update=True
    )
    if group.status != "OPEN":
        raise AppError("This group order is locked and cannot be edited.", code="GROUP_NOT_OPEN", status_code=409)

    item = session.execute(
        select(GroupOrderItem)
        .where(GroupOrderItem.id == item_id, GroupOrderItem.group_order_id == group.id)
        .with_for_update()
    ).scalar_one_or_none()
    if item is None:
        raise AppError("Group order item not found.", code="ITEM_NOT_FOUND", status_code=404)
    if item.member_id != actor.id:
        raise AppError(
            "You can only remove your own items in this group order.",
            code="ITEM_OWNERSHIP_REQUIRED",
            status_code=403,
        )

    session.delete(item)
    group.updated_at = _utc_now()
    session.commit()

    is_host = bool(user is not None and group.host_user_id == user.id and actor.role == "HOST")
    return _build_group_detail(
        session,
        group.id,
        actor_member_id=actor.id,
        is_host=is_host,
        host_default_budget=user.profile.default_budget if (is_host and user and user.profile) else None,
        settings=settings,
    )


def lock_group_order(
    session: Session, group_ref: str, host: User, settings: Settings
) -> GroupOrderDetailResponse:
    group = _load_group(session, group_ref, for_update=True)
    _require_host(group, host)
    if group.status in {"PLACED", "CANCELLED", "EXPIRED"}:
        raise AppError(f"Cannot lock a group order in status '{group.status}'.", code="INVALID_GROUP_STATE", status_code=409)
    now = _utc_now()
    if group.status == "OPEN":
        group.status = "LOCKED"
        group.locked_at = now
        group.updated_at = now
        session.commit()
    host_member_id = session.execute(
        select(GroupOrderMember.id).where(GroupOrderMember.group_order_id == group.id, GroupOrderMember.role == "HOST")
    ).scalar_one()
    return _build_group_detail(
        session,
        group.id,
        actor_member_id=host_member_id,
        is_host=True,
        host_default_budget=host.profile.default_budget if host.profile else None,
        settings=settings,
    )


def cancel_group_order(
    session: Session, group_ref: str, host: User, settings: Settings
) -> GroupOrderDetailResponse:
    group = _load_group(session, group_ref, for_update=True)
    _require_host(group, host)
    if group.status == "PLACED":
        raise AppError("Cannot cancel a group order that has already been placed.", code="GROUP_ALREADY_PLACED", status_code=409)
    if group.confirmation_id_ref is not None:
        conf = session.get(OrderConfirmation, group.confirmation_id_ref)
        if conf is not None and conf.status == "pending":
            conf.status = "invalidated"
    group.status = "CANCELLED"
    group.updated_at = _utc_now()
    session.commit()
    host_member_id = session.execute(
        select(GroupOrderMember.id).where(GroupOrderMember.group_order_id == group.id, GroupOrderMember.role == "HOST")
    ).scalar_one()
    return _build_group_detail(
        session,
        group.id,
        actor_member_id=host_member_id,
        is_host=True,
        host_default_budget=host.profile.default_budget if host.profile else None,
        settings=settings,
    )


def _revalidate_group_items_and_compute(
    session: Session, group: GroupOrder, host: User, settings: Settings
) -> tuple[Restaurant, list[tuple[GroupOrderMember, GroupOrderItem, Dish]], list[PreviewItemSummary], list[dict], int, int, int, int, int, int | None]:
    restaurant = session.execute(
        select(Restaurant).where(Restaurant.id == group.restaurant_id).with_for_update()
    ).scalar_one()
    validate_restaurant_open(restaurant)

    members_by_id = {
        m.id: m
        for m in session.execute(
            select(GroupOrderMember).where(GroupOrderMember.group_order_id == group.id).with_for_update()
        ).scalars().all()
    }
    raw_items = list(
        session.execute(
            select(GroupOrderItem)
            .where(GroupOrderItem.group_order_id == group.id)
            .order_by(GroupOrderItem.member_id.asc(), GroupOrderItem.dish_id.asc())
            .with_for_update()
        ).scalars().all()
    )
    if not raw_items:
        raise AppError("Add at least one item before checking out the group order.", code="GROUP_CART_EMPTY", status_code=400)

    dish_ids = sorted({it.dish_id for it in raw_items})
    dishes_by_id = {
        d.id: d
        for d in session.execute(select(Dish).where(Dish.id.in_(dish_ids)).with_for_update()).scalars().all()
    }

    triples: list[tuple[GroupOrderMember, GroupOrderItem, Dish]] = []
    preview_items: list[PreviewItemSummary] = []
    fp_items: list[dict[str, object]] = []
    line_totals: list[int] = []
    max_prep = 0

    for it in raw_items:
        mem = members_by_id.get(it.member_id)
        dish = dishes_by_id.get(it.dish_id)
        if mem is None or dish is None:
            raise AppError("Group order item or member no longer exists.", code="GROUP_INVALID_ITEM", status_code=409)
        if dish.restaurant_id != restaurant.id:
            raise AppError("Group order contains items from multiple restaurants.", code="GROUP_RESTAURANT_CONFLICT", status_code=409)
        # Re-validate every single dish against THAT participant's independent diet & allergens!
        validate_dish_for_user(_member_pseudo_profile(mem), restaurant, dish)

        lt = dish.price * it.quantity
        line_totals.append(lt)
        max_prep = max(max_prep, dish.prep_minutes)
        triples.append((mem, it, dish))
        preview_items.append(
            PreviewItemSummary(
                dish_id=dish.id,
                dish_name=f"{dish.name} ({mem.display_name})",
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                allergens=list(dish.allergens) if isinstance(dish.allergens, list) else None,
                quantity=it.quantity,
                unit_price=dish.price,
                line_total=lt,
            )
        )
        fp_items.append(
            {"dish_id": f"{mem.id}:{dish.id}", "quantity": it.quantity, "unit_price": dish.price}
        )

    pricing = calculate_pricing(
        line_totals=line_totals,
        delivery_fee_inr=settings.base_delivery_fee_inr,
        service_fee_inr=settings.service_fee_inr,
    )
    host_budget = host.profile.default_budget if host.profile else None
    limits = [b for b in (group.group_budget_limit, host_budget) if b is not None]
    effective_budget = min(limits) if limits else None

    return (
        restaurant,
        triples,
        preview_items,
        fp_items,
        pricing.subtotal,
        pricing.delivery_fee,
        pricing.service_fee,
        pricing.total_amount,
        max_prep,
        effective_budget,
    )


def preview_group_checkout(
    session: Session,
    group_ref: str,
    host: User,
    settings: Settings,
    *,
    delivery_address: str | None = None,
) -> OrderPreviewResponse:
    group = _load_group(session, group_ref, for_update=True)
    _require_host(group, host)
    if group.status in {"PLACED", "CANCELLED", "EXPIRED"}:
        raise AppError(f"Cannot preview checkout for a group in status '{group.status}'.", code="INVALID_GROUP_STATE", status_code=409)
    profile = host.profile
    if profile is None:
        raise AppError("Organizer profile not found.", code="PROFILE_NOT_FOUND", status_code=404)

    address = sanitize_untrusted_text(delivery_address) if (delivery_address and delivery_address.strip()) else (
        sanitize_untrusted_text(profile.default_address) if (profile.default_address and profile.default_address.strip()) else (
            sanitize_untrusted_text(profile.city) if profile.city else ""
        )
    )
    if not address:
        raise AppError("A delivery address is required for group checkout.", code="DELIVERY_ADDRESS_REQUIRED", status_code=400)

    now = _utc_now()
    if group.status == "OPEN":
        group.locked_at = now
    (
        restaurant,
        _triples,
        preview_items,
        fp_items,
        subtotal,
        delivery_fee,
        service_fee,
        total_amount,
        max_prep,
        effective_budget,
    ) = _revalidate_group_items_and_compute(session, group, host, settings)

    budget_eval = evaluate_budget_and_high_value(
        default_budget=effective_budget,
        total_amount=total_amount,
        high_value_threshold_inr=settings.high_value_order_threshold_inr,
    )
    est = estimate_delivery_eta(
        prep_minutes=max_prep,
        restaurant_lat=restaurant.lat,
        restaurant_lng=restaurant.lng,
        user_lat=profile.lat,
        user_lng=profile.lng,
        user_city=profile.city,
        avg_speed_kmh=settings.eta_avg_speed_kmh,
        fallback_travel_minutes=settings.eta_fallback_travel_minutes,
    )
    fingerprint = compute_cart_fingerprint(
        user_id=str(host.id),
        restaurant_id=restaurant.id,
        items=fp_items,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        service_fee=service_fee,
        total_amount=total_amount,
        delivery_address=address,
    )

    if group.confirmation_id_ref is not None:
        old_conf = session.get(OrderConfirmation, group.confirmation_id_ref)
        if old_conf is not None and old_conf.status == "pending":
            old_conf.status = "invalidated"

    raw_conf_id, conf_hash = generate_confirmation_id()
    expires_at = now + timedelta(minutes=settings.confirmation_ttl_minutes)
    conf = OrderConfirmation(
        user_id=host.id,
        cart_id=None,
        restaurant_id=restaurant.id,
        confirmation_id_hash=conf_hash,
        cart_fingerprint=fingerprint,
        cart_snapshot={
            "group_order_id": str(group.id),
            "group_public_id": group.public_id,
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,
            "items": [p.model_dump() for p in preview_items],
            "subtotal": subtotal,
            "delivery_fee": delivery_fee,
            "service_fee": service_fee,
            "quoted_total": total_amount,
        },
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        service_fee=service_fee,
        quoted_total=total_amount,
        eta_minutes=est.eta_minutes,
        delivery_address=address,
        saved_budget_at_preview=effective_budget,
        requires_budget_override=budget_eval.requires_budget_override,
        requires_high_value_confirm=budget_eval.requires_high_value_confirm,
        status="pending",
        expires_at=expires_at,
        created_at=now,
    )
    session.add(conf)
    session.flush()
    group.confirmation_id_ref = conf.id
    group.status = "CHECKOUT_PENDING"
    group.updated_at = now
    session.commit()

    return OrderPreviewResponse(
        confirmation_id=raw_conf_id,
        expires_at=expires_at,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        items=preview_items,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        service_fee=service_fee,
        final_total=total_amount,
        delivery_address=address,
        eta_minutes=est.eta_minutes,
        eta_basis=est.basis,
        dietary_validation=ValidationSummary(
            passed=True,
            status="verified_safe",
            details="All participant dishes verified against each member's independent dietary profile.",
        ),
        allergen_validation=ValidationSummary(
            passed=True,
            status="verified_safe",
            details="All participant dishes verified against each member's independent allergen restrictions.",
        ),
        saved_default_budget=effective_budget,
        budget_excess_inr=budget_eval.budget_excess_inr,
        requires_budget_override=budget_eval.requires_budget_override,
        budget_override_approved=False,
        requires_high_value_confirm=budget_eval.requires_high_value_confirm,
        high_value_approved=False,
        high_value_threshold_inr=settings.high_value_order_threshold_inr,
    )


def _lock_group_confirmation(
    session: Session, group: GroupOrder, host: User, raw_confirmation_id: str
) -> OrderConfirmation:
    conf_hash = sha256_hex(raw_confirmation_id.strip())
    conf = session.execute(
        select(OrderConfirmation)
        .where(
            OrderConfirmation.confirmation_id_hash == conf_hash,
            OrderConfirmation.user_id == host.id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if conf is None or group.confirmation_id_ref != conf.id:
        raise AppError("Group checkout confirmation not found.", code="CONFIRMATION_NOT_FOUND", status_code=404)
    if conf.status == "consumed":
        raise AppError("This group order confirmation has already been used.", code="CONFIRMATION_ALREADY_USED", status_code=409)
    if conf.status == "invalidated":
        raise AppError("This group confirmation was invalidated. Generate a fresh preview.", code="CONFIRMATION_INVALIDATED", status_code=409)
    if conf.status == "expired" or conf.expires_at <= _utc_now():
        conf.status = "expired"
        session.commit()
        raise AppError("This group confirmation has expired. Generate a fresh preview.", code="CONFIRMATION_EXPIRED", status_code=409)
    return conf


def _verify_live_group_matches_confirmation(
    session: Session,
    group: GroupOrder,
    host: User,
    conf: OrderConfirmation,
    settings: Settings,
):
    """Re-verify live group items, prices, open restaurant, and member guardrails."""
    revalidated = _revalidate_group_items_and_compute(session, group, host, settings)
    restaurant, _triples, _preview_items, fp_items, subtotal, delivery_fee, service_fee, total_amount, _max_prep, _effective_budget = revalidated
    address = conf.delivery_address or ""
    live_fp = compute_cart_fingerprint(
        user_id=str(host.id),
        restaurant_id=restaurant.id,
        items=fp_items,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        service_fee=service_fee,
        total_amount=total_amount,
        delivery_address=address,
    )
    if live_fp != conf.cart_fingerprint or total_amount != conf.quoted_total:
        conf.status = "invalidated"
        session.commit()
        raise AppError(
            "Group cart contents or prices changed after preview. Generate a fresh preview.",
            code="CART_MODIFIED_AFTER_PREVIEW",
            status_code=409,
        )
    return revalidated


def approve_group_budget(
    session: Session, group_ref: str, host: User, raw_confirmation_id: str, settings: Settings
) -> ApprovalResponse:
    group = _load_group(session, group_ref, for_update=True)
    _require_host(group, host)
    if group.status != "CHECKOUT_PENDING":
        raise AppError(f"Cannot approve budget for a group in status '{group.status}'.", code="INVALID_GROUP_STATE", status_code=409)
    conf = _lock_group_confirmation(session, group, host, raw_confirmation_id)
    if not conf.requires_budget_override:
        raise AppError("Budget override approval is not required.", code="APPROVAL_NOT_REQUIRED", status_code=400)
    _verify_live_group_matches_confirmation(session, group, host, conf, settings)
    now = _utc_now()
    conf.budget_override_approved = True
    conf.budget_override_approved_at = now
    conf.budget_override_approved_total = conf.quoted_total
    session.commit()
    ready = (not conf.requires_budget_override or conf.budget_override_approved) and (
        not conf.requires_high_value_confirm or conf.high_value_approved
    )
    return ApprovalResponse(
        confirmation_status=conf.status,
        approval_type="budget_override",
        approved=True,
        approved_at=now,
        approved_total=conf.quoted_total,
        requires_budget_override=conf.requires_budget_override,
        budget_override_approved=conf.budget_override_approved,
        requires_high_value_confirm=conf.requires_high_value_confirm,
        high_value_approved=conf.high_value_approved,
        ready_to_place=ready,
    )


def approve_group_high_value(
    session: Session, group_ref: str, host: User, raw_confirmation_id: str, settings: Settings
) -> ApprovalResponse:
    group = _load_group(session, group_ref, for_update=True)
    _require_host(group, host)
    if group.status != "CHECKOUT_PENDING":
        raise AppError(f"Cannot approve high-value order for a group in status '{group.status}'.", code="INVALID_GROUP_STATE", status_code=409)
    conf = _lock_group_confirmation(session, group, host, raw_confirmation_id)
    if not conf.requires_high_value_confirm:
        raise AppError("High-value approval is not required.", code="APPROVAL_NOT_REQUIRED", status_code=400)
    _verify_live_group_matches_confirmation(session, group, host, conf, settings)
    now = _utc_now()
    conf.high_value_approved = True
    conf.high_value_approved_at = now
    conf.high_value_approved_total = conf.quoted_total
    session.commit()
    ready = (not conf.requires_budget_override or conf.budget_override_approved) and (
        not conf.requires_high_value_confirm or conf.high_value_approved
    )
    return ApprovalResponse(
        confirmation_status=conf.status,
        approval_type="high_value",
        approved=True,
        approved_at=now,
        approved_total=conf.quoted_total,
        requires_budget_override=conf.requires_budget_override,
        budget_override_approved=conf.budget_override_approved,
        requires_high_value_confirm=conf.requires_high_value_confirm,
        high_value_approved=conf.high_value_approved,
        ready_to_place=ready,
    )


def confirm_group_checkout(
    session: Session,
    group_ref: str,
    host: User,
    raw_confirmation_id: str,
    settings: Settings,
) -> Order:
    group = _load_group(session, group_ref, for_update=True)
    _require_host(group, host)
    if group.status == "PLACED":
        raise AppError("This group order has already been placed.", code="GROUP_ALREADY_PLACED", status_code=409)
    if group.status != "CHECKOUT_PENDING":
        raise AppError(f"Cannot confirm checkout for a group in status '{group.status}'.", code="INVALID_GROUP_STATE", status_code=409)
    conf = _lock_group_confirmation(session, group, host, raw_confirmation_id)

    (
        restaurant,
        triples,
        _preview_items,
        _fp_items,
        subtotal,
        delivery_fee,
        service_fee,
        total_amount,
        _max_prep,
        effective_budget,
    ) = _verify_live_group_matches_confirmation(session, group, host, conf, settings)

    address = conf.delivery_address or ""

    budget_eval = evaluate_budget_and_high_value(
        default_budget=effective_budget,
        total_amount=total_amount,
        high_value_threshold_inr=settings.high_value_order_threshold_inr,
    )
    needs_budget = conf.requires_budget_override or budget_eval.requires_budget_override
    needs_hv = conf.requires_high_value_confirm or budget_eval.requires_high_value_confirm

    if needs_budget and (
        not conf.budget_override_approved or conf.budget_override_approved_total != total_amount
    ):
        raise AppError(
            "Explicit budget override approval is required before placing this group order.",
            code="BUDGET_OVERRIDE_REQUIRED",
            status_code=409,
        )
    if needs_hv and (
        not conf.high_value_approved or conf.high_value_approved_total != total_amount
    ):
        raise AppError(
            f"Explicit high-value order confirmation is required for orders exceeding ₹{settings.high_value_order_threshold_inr}.",
            code="HIGH_VALUE_CONFIRMATION_REQUIRED",
            status_code=409,
        )

    now = _utc_now()
    order_number = f"TWG-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"
    order = Order(
        user_id=host.id,
        restaurant_id=restaurant.id,
        confirmation_id_ref=conf.id,
        order_number=order_number,
        status="PLACED",
        status_updated_at=now,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        service_fee=service_fee,
        total_amount=total_amount,
        delivery_address=address,
        eta_minutes=conf.eta_minutes,
        estimated_delivery_time=now + timedelta(minutes=conf.eta_minutes) if conf.eta_minutes else None,
        budget_override_used=needs_budget,
        high_value_confirmed=needs_hv,
    )
    session.add(order)
    session.flush()

    for mem, it, dish in triples:
        session.add(
            OrderItem(
                order_id=order.id,
                dish_id=dish.id,
                dish_name_snapshot=f"{dish.name} ({mem.display_name})"[:160],
                veg_type_snapshot=dish.veg_type,
                jain_friendly_snapshot=dish.jain_friendly,
                allergens_snapshot=list(dish.allergens) if isinstance(dish.allergens, list) else None,
                quantity=it.quantity,
                unit_price=dish.price,
                total_price=dish.price * it.quantity,
            )
        )
    history = OrderStatusHistory(
        order_id=order.id,
        previous_status=None,
        new_status="PLACED",
        actor="user",
        changed_at=now,
        description=f"Consolidated group order placed for '{group.title}' ({len(triples)} line item(s)).",
    )
    session.add(history)
    session.flush()
    event = record_order_event_in_tx(
        session,
        order=order,
        history=history,
        previous_status=None,
        new_status="PLACED",
        actor="user",
        message="Your group order has been placed.",
        occurred_at=now,
    )
    event_payload = serialize_order_event(event)

    conf.status = "consumed"
    conf.consumed_at = now
    group.status = "PLACED"
    group.placed_order_id = order.id
    group.updated_at = now

    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise AppError("This group order has already been placed.", code="GROUP_ALREADY_PLACED", status_code=409) from exc

    order_event_broker.publish_after_commit(event_payload)

    return session.execute(
        select(Order)
        .options(joinedload(Order.restaurant), joinedload(Order.items), joinedload(Order.status_history))
        .where(Order.id == order.id)
    ).unique().scalar_one()
