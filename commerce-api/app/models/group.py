"""Collaborative group ordering ORM models (hashed invites & scoped member tokens)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, utc_now

GROUP_ORDER_STATUSES = (
    "OPEN",
    "LOCKED",
    "CHECKOUT_PENDING",
    "PLACED",
    "CANCELLED",
    "EXPIRED",
)
GROUP_MEMBER_ROLES = ("HOST", "MEMBER", "GUEST")


class GroupOrder(TimestampMixin, Base):
    """Shared restaurant ordering session hosted by an authenticated user."""

    __tablename__ = "group_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('OPEN', 'LOCKED', 'CHECKOUT_PENDING', 'PLACED', 'CANCELLED', 'EXPIRED')",
            name="status_allowed",
        ),
        CheckConstraint(
            "group_budget_limit IS NULL OR group_budget_limit > 0",
            name="group_budget_limit_positive",
        ),
        CheckConstraint(
            "participant_limit >= 2 AND participant_limit <= 50",
            name="participant_limit_range",
        ),
        Index("ix_group_orders_host_status", "host_user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    host_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    restaurant_id: Mapped[str] = mapped_column(
        String(16),
        ForeignKey("restaurants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="OPEN", server_default="OPEN", index=True
    )
    group_budget_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    participant_limit: Mapped[int] = mapped_column(
        Integer, nullable=False, default=10, server_default="10"
    )
    ordering_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    invite_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmation_id_ref: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("order_confirmations.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )
    placed_order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )

    host: Mapped["User"] = relationship()
    restaurant: Mapped["Restaurant"] = relationship()
    members: Mapped[list["GroupOrderMember"]] = relationship(
        back_populates="group_order", cascade="all, delete-orphan"
    )
    items: Mapped[list["GroupOrderItem"]] = relationship(
        back_populates="group_order", cascade="all, delete-orphan"
    )
    invites: Mapped[list["GroupOrderInvite"]] = relationship(
        back_populates="group_order", cascade="all, delete-orphan"
    )
    confirmation: Mapped["OrderConfirmation | None"] = relationship()
    placed_order: Mapped["Order | None"] = relationship()


class GroupOrderMember(Base):
    """Participant in a group order with independent diet and allergen profile."""

    __tablename__ = "group_order_members"
    __table_args__ = (
        CheckConstraint(
            "diet IN ('veg', 'nonveg', 'jain', 'eggetarian')",
            name="diet_allowed",
        ),
        CheckConstraint(
            "role IN ('HOST', 'MEMBER', 'GUEST')",
            name="role_allowed",
        ),
        Index("ix_group_order_members_group_user", "group_order_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    diet: Mapped[str] = mapped_column(
        String(16), nullable=False, default="veg", server_default="veg"
    )
    allergens: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    role: Mapped[str] = mapped_column(
        String(16), nullable=False, default="GUEST", server_default="GUEST"
    )
    # SHA-256 hash of scoped member token (tg_grp_...); never store raw token.
    access_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )

    group_order: Mapped["GroupOrder"] = relationship(back_populates="members")
    user: Mapped["User | None"] = relationship()
    items: Mapped[list["GroupOrderItem"]] = relationship(
        back_populates="member", cascade="all, delete-orphan"
    )


class GroupOrderItem(TimestampMixin, Base):
    """Individual dish contribution owned by a single group order member."""

    __tablename__ = "group_order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0 AND quantity <= 50", name="quantity_range"),
        CheckConstraint("unit_price_snapshot > 0", name="unit_price_positive"),
        Index("ix_group_order_items_group_member", "group_order_id", "member_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    member_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_order_members.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dish_id: Mapped[str] = mapped_column(
        String(16),
        ForeignKey("dishes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)

    group_order: Mapped["GroupOrder"] = relationship(back_populates="items")
    member: Mapped["GroupOrderMember"] = relationship(back_populates="items")
    dish: Mapped["Dish"] = relationship()


class GroupOrderInvite(Base):
    """Hashed, revocable, expiring, usage-limited invitation token for a group order."""

    __tablename__ = "group_order_invites"
    __table_args__ = (
        CheckConstraint("usage_limit > 0 AND usage_limit <= 200", name="usage_limit_range"),
        CheckConstraint("usage_count >= 0", name="usage_count_non_negative"),
        Index("ix_group_order_invites_group_expires", "group_order_id", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    invite_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    usage_limit: Mapped[int] = mapped_column(
        Integer, nullable=False, default=10, server_default="10"
    )
    usage_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    group_order: Mapped["GroupOrder"] = relationship(back_populates="invites")
