"""SQLAlchemy 2.0 ORM models exported for Alembic metadata discovery."""

from app.models.cart import Cart, CartItem
from app.models.catalog import Dish, Restaurant
from app.models.group import GroupOrder, GroupOrderInvite, GroupOrderItem, GroupOrderMember
from app.models.order import Order, OrderConfirmation, OrderItem, OrderStatusHistory
from app.models.order_event import OrderEvent
from app.models.preference import UserPreference
from app.models.user import McpToken, RevokedToken, User, UserProfile

__all__ = [
    "User",
    "UserProfile",
    "McpToken",
    "RevokedToken",
    "Restaurant",
    "Dish",
    "Cart",
    "CartItem",
    "OrderConfirmation",
    "Order",
    "OrderItem",
    "OrderStatusHistory",
    "OrderEvent",
    "GroupOrder",
    "GroupOrderMember",
    "GroupOrderItem",
    "GroupOrderInvite",
    "UserPreference",
]
