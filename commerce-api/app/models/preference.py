"""Persistent, user-isolated food preference memory ORM model (Commerce API owned)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

ALLOWED_PREFERENCE_CATEGORIES = (
    "preferred_cuisine",
    "frequent_dish",
    "preferred_restaurant",
    "typical_spending",
    "preferred_portion",
    "preferred_spice",
    "preferred_time",
    "explicit_preference",
    "disliked_item",
    "avoided_restaurant",
)

ALLOWED_PREFERENCE_SOURCES = (
    "explicit",
    "order_history",
    "inferred",
)


class UserPreference(TimestampMixin, Base):
    """Structured preference record owned strictly by one user.

    Preference records are soft guidance signals ONLY: they must NEVER override
    dietary restrictions, allergen checks, saved default budgets, high-value
    approvals, or transactional confirmation gates.
    """

    __tablename__ = "user_preferences"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "category",
            "normalized_key",
            name="uq_user_preferences_owner_cat_key",
        ),
        CheckConstraint(
            "category IN ("
            "'preferred_cuisine', 'frequent_dish', 'preferred_restaurant', "
            "'typical_spending', 'preferred_portion', 'preferred_spice', "
            "'preferred_time', 'explicit_preference', 'disliked_item', "
            "'avoided_restaurant'"
            ")",
            name="category_allowed",
        ),
        CheckConstraint(
            "source IN ('explicit', 'order_history', 'inferred')",
            name="source_allowed",
        ),
        CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name="confidence_range",
        ),
        CheckConstraint(
            "evidence_count >= 0",
            name="evidence_count_non_negative",
        ),
        Index("ix_user_preferences_user_active", "user_id", "is_active"),
        Index("ix_user_preferences_user_cat", "user_id", "category"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    normalized_key: Mapped[str] = mapped_column(String(160), nullable=False)
    value: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    source: Mapped[str] = mapped_column(
        String(24), nullable=False, default="explicit", server_default="explicit"
    )
    confidence: Mapped[float] = mapped_column(
        Float, nullable=False, default=1.0, server_default="1.0"
    )
    evidence_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    evidence_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    user: Mapped["User"] = relationship(back_populates="preferences")
