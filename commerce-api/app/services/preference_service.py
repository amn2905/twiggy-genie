"""Persistent, user-isolated preference memory service and deterministic order-history learner.

Commerce API is the authoritative owner of `user_preferences` and order history.
Preferences are strictly soft ranking/context hints and NEVER override dietary
restrictions, allergens, saved default budgets, high-value approvals, or
order-confirmation gates.
"""

from __future__ import annotations

import re
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.models.order import Order, OrderItem
from app.models.preference import UserPreference
from app.models.user import User, UserProfile
from app.schemas.preference import (
    PreferenceClearResponse,
    PreferenceCreateRequest,
    PreferenceResponse,
    PreferenceSyncResponse,
    PreferenceUpdateRequest,
)
from app.utils.text import sanitize_untrusted_text

LEARNED_TTL_DAYS = 90
MIN_RECURRING_EVIDENCE = 2
MAX_ORDERS_ANALYZED = 100
_PORTION_RE = re.compile(r"\((regular|large|small|half|full|family|mini)\)", re.IGNORECASE)
_INJECTION_NOTE_RE = re.compile(r"[<>`]")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _clean_text(value: Any, *, max_len: int = 120) -> str:
    raw = sanitize_untrusted_text(str(value or ""))
    # Strip delimiter chars defensively so stored text stays strictly inert.
    cleaned = _INJECTION_NOTE_RE.sub("", raw).strip()
    return cleaned[:max_len]


def _sanitize_value_dict(value: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in value.items():
        key = _clean_text(k, max_len=40)
        if not key:
            continue
        if isinstance(v, str):
            out[key] = _clean_text(v, max_len=160)
        elif isinstance(v, (bool, int, float)):
            out[key] = v
        elif v is None:
            out[key] = None
        elif isinstance(v, list):
            out[key] = [_clean_text(item, max_len=80) for item in v[:10]]
        elif isinstance(v, dict):
            out[key] = {
                _clean_text(sk, max_len=32): _clean_text(sv, max_len=120)
                for sk, sv in list(v.items())[:8]
            }
    return out


def _derive_normalized_key(category: str, value: dict[str, Any]) -> str:
    # Singleton categories MUST use a stable key so explicit updates always override
    # inferred/order-history rows and never create duplicates.
    if category == "typical_spending":
        return "order_spend_range"
    if category == "preferred_spice":
        return "spice_level"
    if category == "preferred_portion":
        return "portion_size"
    if category == "preferred_time":
        return "ordering_period"

    for field in ("key", "restaurant_id", "dish_id", "name", "cuisine", "label", "level", "portion", "period", "text", "item"):
        raw = value.get(field)
        if raw is not None and str(raw).strip():
            slug = re.sub(r"[^a-z0-9]+", "_", str(raw).strip().lower()).strip("_")
            if slug:
                return slug[:140]
    fallback = re.sub(r"[^a-z0-9]+", "_", str(sorted(value.items())).lower()).strip("_")
    return (fallback or category)[:140]


def _meal_period_from_utc(dt: datetime, tz_name: str = "Asia/Kolkata") -> str:
    local = dt.astimezone(ZoneInfo(tz_name))
    hhmm = local.hour * 60 + local.minute
    if 300 <= hhmm < 660:
        return "breakfast"
    if 660 <= hhmm < 960:
        return "lunch"
    if 960 <= hhmm < 1170:
        return "evening_snacks"
    if 1170 <= hhmm < 1410:
        return "dinner"
    return "late_night"


def _confidence_from_count(count: int, total: int) -> float:
    """Bounded deterministic confidence reflecting recurring evidence strength."""
    if count <= 0 or total <= 0:
        return 0.0
    freq_score = min(1.0, count / max(total, 2))
    volume_bonus = min(0.45, (count - 1) * 0.15)
    return round(min(0.95, 0.35 + freq_score * 0.35 + volume_bonus), 2)


def _spice_bucket(level: int) -> str:
    if level <= 1:
        return "mild"
    if level <= 3:
        return "medium"
    return "spicy"


def list_user_preferences(
    session: Session,
    user: User,
    *,
    include_inactive: bool = False,
    category: str | None = None,
    limit: int = 50,
) -> tuple[bool, list[UserPreference]]:
    profile = user.profile
    learning_enabled = bool(profile.preference_learning_enabled) if profile else True
    now = _utc_now()

    stmt = select(UserPreference).where(UserPreference.user_id == user.id)
    if category:
        stmt = stmt.where(UserPreference.category == category)
    if not include_inactive:
        stmt = stmt.where(
            UserPreference.is_active.is_(True),
            or_(UserPreference.expires_at.is_(None), UserPreference.expires_at > now),
        )
    stmt = stmt.order_by(UserPreference.updated_at.desc()).limit(max(1, min(limit, 100)))
    rows = list(session.execute(stmt).scalars().all())

    # Prioritize explicit > order_history > inferred, then confidence desc.
    source_rank = {"explicit": 0, "order_history": 1, "inferred": 2}
    rows.sort(
        key=lambda r: (
            source_rank.get(r.source, 3),
            -float(r.confidence),
            -int(r.evidence_count),
            r.category,
        )
    )
    return learning_enabled, rows


def upsert_explicit_preference(
    session: Session,
    user: User,
    payload: PreferenceCreateRequest,
) -> UserPreference:
    clean_value = _sanitize_value_dict(payload.value)
    if not clean_value:
        raise AppError(
            "Preference value contained no valid fields.",
            code="VALIDATION_ERROR",
            status_code=422,
        )
    norm_key = _derive_normalized_key(payload.category, clean_value)
    now = _utc_now()

    existing = session.execute(
        select(UserPreference).where(
            UserPreference.user_id == user.id,
            UserPreference.category == payload.category,
            UserPreference.normalized_key == norm_key,
        )
    ).scalar_one_or_none()

    if existing is not None:
        existing.value = clean_value
        existing.source = "explicit"
        existing.confidence = 1.0
        existing.evidence_count = max(1, int(existing.evidence_count))
        existing.evidence_summary = "Explicitly updated by user."
        existing.is_active = payload.is_active
        existing.expires_at = None
        existing.updated_at = now
        session.commit()
        session.refresh(existing)
        return existing

    pref = UserPreference(
        user_id=user.id,
        category=payload.category,
        normalized_key=norm_key,
        value=clean_value,
        source="explicit",
        confidence=1.0,
        evidence_count=1,
        evidence_summary="Explicitly saved by user.",
        is_active=payload.is_active,
        expires_at=None,
    )
    session.add(pref)
    session.commit()
    session.refresh(pref)
    return pref


def update_user_preference(
    session: Session,
    user: User,
    preference_id: uuid.UUID,
    payload: PreferenceUpdateRequest,
) -> UserPreference:
    pref = session.execute(
        select(UserPreference).where(
            UserPreference.id == preference_id,
            UserPreference.user_id == user.id,
        )
    ).scalar_one_or_none()
    if pref is None:
        raise AppError("Preference not found.", code="PREFERENCE_NOT_FOUND", status_code=404)

    if payload.value is not None:
        clean_value = _sanitize_value_dict(payload.value)
        if not clean_value:
            raise AppError(
                "Preference value contained no valid fields.",
                code="VALIDATION_ERROR",
                status_code=422,
            )
        pref.value = clean_value
    if payload.is_active is not None:
        pref.is_active = payload.is_active
    pref.source = "explicit"
    pref.confidence = 1.0
    pref.evidence_summary = "Explicitly corrected by user."
    pref.expires_at = None
    pref.updated_at = _utc_now()
    session.commit()
    session.refresh(pref)
    return pref


def delete_user_preference(
    session: Session,
    user: User,
    preference_id: uuid.UUID,
) -> None:
    pref = session.execute(
        select(UserPreference).where(
            UserPreference.id == preference_id,
            UserPreference.user_id == user.id,
        )
    ).scalar_one_or_none()
    if pref is None:
        raise AppError("Preference not found.", code="PREFERENCE_NOT_FOUND", status_code=404)
    session.delete(pref)
    session.commit()


def clear_user_preferences(
    session: Session,
    user: User,
    *,
    scope: str = "learned",
    category: str | None = None,
) -> PreferenceClearResponse:
    if scope not in {"learned", "all"}:
        raise AppError("Scope must be 'learned' or 'all'.", code="VALIDATION_ERROR", status_code=422)

    stmt = delete(UserPreference).where(UserPreference.user_id == user.id)
    if scope == "learned":
        stmt = stmt.where(UserPreference.source.in_(("order_history", "inferred")))
    if category:
        stmt = stmt.where(UserPreference.category == category)
    result = session.execute(stmt)
    session.commit()

    remaining = list(
        session.execute(select(UserPreference.id).where(UserPreference.user_id == user.id)).scalars().all()
    )
    return PreferenceClearResponse(
        scope=scope,  # type: ignore[arg-type]
        deleted_count=int(result.rowcount or 0),
        remaining_count=len(remaining),
    )


def update_learning_setting(
    session: Session,
    user: User,
    *,
    learning_enabled: bool,
) -> bool:
    profile = user.profile
    if profile is None:
        raise AppError("User profile not found.", code="PROFILE_NOT_FOUND", status_code=404)
    profile.preference_learning_enabled = bool(learning_enabled)
    session.commit()
    return bool(profile.preference_learning_enabled)


def sync_preferences_from_orders(
    session: Session,
    user_id: uuid.UUID,
    *,
    now: datetime | None = None,
) -> PreferenceSyncResponse:
    """Deterministically derive recurring preferences from COMPLETED (`DELIVERED`) orders only.

    - Excludes `CANCELLED` and in-progress orders.
    - Requires >= 2 supporting observations before creating/updating learned preferences.
    - Never overwrites or reactivates `explicit` records.
    - Respects `user_profiles.preference_learning_enabled`.
    """
    current_time = now or _utc_now()
    profile = session.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()
    user = session.get(User, user_id)
    if user is None or profile is None:
        return PreferenceSyncResponse(
            learning_enabled=False,
            analyzed_completed_orders=0,
            created_or_updated=0,
            skipped_explicit_overrides=0,
            preferences=[],
        )

    if not profile.preference_learning_enabled:
        _, existing_prefs = list_user_preferences(session, user, include_inactive=False)
        return PreferenceSyncResponse(
            learning_enabled=False,
            analyzed_completed_orders=0,
            created_or_updated=0,
            skipped_explicit_overrides=0,
            preferences=[PreferenceResponse.model_validate(p) for p in existing_prefs],
        )

    orders = list(
        session.execute(
            select(Order)
            .options(
                joinedload(Order.restaurant),
                joinedload(Order.items).joinedload(OrderItem.dish),
            )
            .where(Order.user_id == user_id, Order.status == "DELIVERED")
            .order_by(Order.created_at.desc())
            .limit(MAX_ORDERS_ANALYZED)
        )
        .unique()
        .scalars()
        .all()
    )

    if len(orders) < MIN_RECURRING_EVIDENCE:
        _, existing_prefs = list_user_preferences(session, user, include_inactive=False)
        return PreferenceSyncResponse(
            learning_enabled=True,
            analyzed_completed_orders=len(orders),
            created_or_updated=0,
            skipped_explicit_overrides=0,
            preferences=[PreferenceResponse.model_validate(p) for p in existing_prefs],
        )

    existing_rows = list(
        session.execute(select(UserPreference).where(UserPreference.user_id == user_id)).scalars().all()
    )
    by_key: dict[tuple[str, str], UserPreference] = {
        (r.category, r.normalized_key): r for r in existing_rows
    }
    avoided_rest_keys = {
        _clean_text(r.value.get("name") or r.value.get("restaurant_id") or r.normalized_key, max_len=100).lower()
        for r in existing_rows
        if r.category == "avoided_restaurant" and r.is_active
    }
    disliked_dish_keys = {
        _clean_text(r.value.get("name") or r.value.get("item") or r.normalized_key, max_len=100).lower()
        for r in existing_rows
        if r.category == "disliked_item" and r.is_active
    }

    cuisine_counts: Counter[str] = Counter()
    rest_counts: Counter[str] = Counter()
    rest_names: dict[str, str] = {}
    dish_counts: Counter[str] = Counter()
    dish_names: dict[str, str] = {}
    spice_counts: Counter[str] = Counter()
    portion_counts: Counter[str] = Counter()
    period_counts: Counter[str] = Counter()
    totals: list[int] = []

    for order in orders:
        totals.append(int(order.total_amount))
        period_counts[_meal_period_from_utc(order.created_at)] += 1
        if order.restaurant is not None:
            rname = _clean_text(order.restaurant.name, max_len=120)
            rcuisine = _clean_text(order.restaurant.cuisine, max_len=64)
            if rcuisine:
                cuisine_counts[rcuisine] += 1
            if order.restaurant_id:
                rest_counts[order.restaurant_id] += 1
                rest_names[order.restaurant_id] = rname or order.restaurant_id

        seen_dishes_in_order: set[str] = set()
        for item in order.items:
            dname = _clean_text(item.dish_name_snapshot, max_len=120)
            # Count distinct orders containing a dish to avoid 1 big group/office order skewing memory.
            if item.dish_id not in seen_dishes_in_order:
                seen_dishes_in_order.add(item.dish_id)
                dish_counts[item.dish_id] += 1
                dish_names[item.dish_id] = dname or item.dish_id
            m_portion = _PORTION_RE.search(item.dish_name_snapshot or "")
            if m_portion:
                portion_counts[m_portion.group(1).lower()] += 1
            if item.dish is not None and item.dish.spice_level is not None:
                spice_counts[_spice_bucket(int(item.dish.spice_level))] += 1

    candidates: list[tuple[str, str, dict[str, Any], str, float, int, str]] = []
    n_orders = len(orders)
    ttl_expiry = current_time + timedelta(days=LEARNED_TTL_DAYS)

    for cuisine, cnt in cuisine_counts.most_common(3):
        if cnt >= MIN_RECURRING_EVIDENCE:
            norm = re.sub(r"[^a-z0-9]+", "_", cuisine.lower()).strip("_")[:140]
            candidates.append(
                (
                    "preferred_cuisine",
                    norm,
                    {"cuisine": cuisine},
                    "order_history",
                    _confidence_from_count(cnt, n_orders),
                    cnt,
                    f"Ordered {cuisine} in {cnt} of {n_orders} completed orders.",
                )
            )

    for rid, cnt in rest_counts.most_common(3):
        if cnt >= MIN_RECURRING_EVIDENCE:
            rname = rest_names[rid]
            if rname.lower() in avoided_rest_keys or rid.lower() in avoided_rest_keys:
                continue
            norm = re.sub(r"[^a-z0-9]+", "_", rid.lower()).strip("_")[:140]
            candidates.append(
                (
                    "preferred_restaurant",
                    norm,
                    {"restaurant_id": rid, "name": rname},
                    "order_history",
                    _confidence_from_count(cnt, n_orders),
                    cnt,
                    f"Ordered from {rname} {cnt} times across completed orders.",
                )
            )

    for did, cnt in dish_counts.most_common(5):
        if cnt >= MIN_RECURRING_EVIDENCE:
            dname = dish_names[did]
            if dname.lower() in disliked_dish_keys or did.lower() in disliked_dish_keys:
                continue
            norm = re.sub(r"[^a-z0-9]+", "_", did.lower()).strip("_")[:140]
            candidates.append(
                (
                    "frequent_dish",
                    norm,
                    {"dish_id": did, "name": dname},
                    "order_history",
                    _confidence_from_count(cnt, n_orders),
                    cnt,
                    f"Ordered {dname} in {cnt} completed orders.",
                )
            )

    if totals and n_orders >= MIN_RECURRING_EVIDENCE:
        low_inr = min(totals)
        high_inr = max(totals)
        avg_inr = round(sum(totals) / len(totals))
        candidates.append(
            (
                "typical_spending",
                "order_spend_range",
                {"min_inr": low_inr, "max_inr": high_inr, "avg_inr": avg_inr},
                "inferred",
                _confidence_from_count(n_orders, max(n_orders, 3)),
                n_orders,
                f"Typical completed order total ranges ₹{low_inr}–₹{high_inr} (avg ₹{avg_inr}).",
            )
        )

    if spice_counts:
        top_spice, sp_cnt = spice_counts.most_common(1)[0]
        if sp_cnt >= MIN_RECURRING_EVIDENCE:
            candidates.append(
                (
                    "preferred_spice",
                    "spice_level",
                    {"level": top_spice},
                    "inferred",
                    _confidence_from_count(sp_cnt, sum(spice_counts.values())),
                    sp_cnt,
                    f"Chose {top_spice} dishes {sp_cnt} times in completed orders.",
                )
            )

    if portion_counts:
        top_portion, po_cnt = portion_counts.most_common(1)[0]
        if po_cnt >= MIN_RECURRING_EVIDENCE:
            candidates.append(
                (
                    "preferred_portion",
                    "portion_size",
                    {"portion": top_portion},
                    "inferred",
                    _confidence_from_count(po_cnt, sum(portion_counts.values())),
                    po_cnt,
                    f"Selected {top_portion} portions {po_cnt} times in completed orders.",
                )
            )

    if period_counts:
        top_period, tm_cnt = period_counts.most_common(1)[0]
        if tm_cnt >= MIN_RECURRING_EVIDENCE:
            candidates.append(
                (
                    "preferred_time",
                    "ordering_period",
                    {"period": top_period},
                    "inferred",
                    _confidence_from_count(tm_cnt, n_orders),
                    tm_cnt,
                    f"Most frequent completed ordering window: {top_period.replace('_', ' ')} ({tm_cnt}/{n_orders}).",
                )
            )

    changed = 0
    skipped_explicit = 0
    for cat, norm, val, src, conf, ev_count, ev_summary in candidates:
        existing = by_key.get((cat, norm))
        if existing is not None:
            if existing.source == "explicit":
                skipped_explicit += 1
                continue
            existing.value = val
            existing.source = src
            existing.confidence = conf
            existing.evidence_count = ev_count
            existing.evidence_summary = ev_summary
            existing.is_active = True
            existing.expires_at = ttl_expiry
            existing.updated_at = current_time
            changed += 1
        else:
            row = UserPreference(
                user_id=user_id,
                category=cat,
                normalized_key=norm,
                value=val,
                source=src,
                confidence=conf,
                evidence_count=ev_count,
                evidence_summary=ev_summary,
                is_active=True,
                expires_at=ttl_expiry,
            )
            session.add(row)
            by_key[(cat, norm)] = row
            changed += 1

    if changed > 0:
        session.commit()

    _, final_rows = list_user_preferences(session, user, include_inactive=False)
    return PreferenceSyncResponse(
        learning_enabled=True,
        analyzed_completed_orders=n_orders,
        created_or_updated=changed,
        skipped_explicit_overrides=skipped_explicit,
        preferences=[PreferenceResponse.model_validate(p) for p in final_rows],
    )
