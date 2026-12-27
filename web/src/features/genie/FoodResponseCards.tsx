import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Flame,
  Minus,
  Plus,
  Radio,
  RefreshCw,
  ShoppingBag,
  Sparkles,
  Star,
  Trash2,
  UtensilsCrossed,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  isTerminalOrderStatus,
  useOrderLiveTracking,
} from "@/lib/sse/orderStream";
import type {
  StructuredCart,
  StructuredDish,
  StructuredOrder,
  StructuredResponseData,
  StructuredRestaurant,
} from "@/types/api";
import { formatDateTime, formatInr } from "@/lib/utils";

function spiceText(level?: number | null): string | null {
  if (level === null || level === undefined) return null;
  if (level <= 1) return `${level}/5 — Very mild`;
  if (level === 2) return `${level}/5 — Mild`;
  if (level === 3) return `${level}/5 — Medium`;
  if (level === 4) return `${level}/5 — Spicy`;
  return `${level}/5 — Extra spicy`;
}

function dietBadge(vegType?: "veg" | "egg" | "nonveg" | null): {
  label: string;
  variant: "success" | "warning" | "danger" | "neutral";
} {
  if (vegType === "veg") return { label: "Vegetarian", variant: "success" };
  if (vegType === "egg") return { label: "Eggetarian", variant: "warning" };
  if (vegType === "nonveg") return { label: "Non-vegetarian", variant: "danger" };
  return { label: "Diet info unavailable", variant: "neutral" };
}

/**
 * Strictly conservative allergen phrasing — NEVER says "allergen-free" or "safe for everyone".
 */
export function formatAllergenNotice(allergens?: string[] | null): {
  text: string;
  tone: "neutral" | "warning" | "danger";
} {
  if (allergens === null || allergens === undefined) {
    return { text: "Allergen information unavailable.", tone: "warning" };
  }
  const clean = allergens.map((a) => String(a).trim()).filter(Boolean);
  if (clean.length === 0) {
    return { text: "No allergens listed by the restaurant.", tone: "neutral" };
  }
  return { text: `Contains: ${clean.join(", ")}.`, tone: "danger" };
}

function RestaurantCard({
  restaurant,
  onViewMenu,
  disabled,
}: {
  restaurant: StructuredRestaurant;
  onViewMenu: (name: string) => void;
  disabled: boolean;
}) {
  return (
    <div className="flex flex-col justify-between gap-3 rounded-2xl border border-line bg-surface p-3.5 shadow-sm">
      <div className="space-y-1.5">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h4 className="truncate text-sm font-bold text-ink">{restaurant.name}</h4>
            <p className="text-xs text-ink-muted">
              {restaurant.cuisine}
              {restaurant.city ? ` · ${restaurant.city}` : ""}
            </p>
          </div>
          {restaurant.is_open === false ? (
            <Badge variant="danger">Closed</Badge>
          ) : restaurant.is_open === true ? (
            <Badge variant="success">Open</Badge>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs text-ink-muted">
          {restaurant.rating != null ? (
            <span className="inline-flex items-center gap-1 font-medium text-ink">
              <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
              {Number(restaurant.rating).toFixed(1)}
            </span>
          ) : null}
          {restaurant.estimated_eta_minutes != null ? (
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3.5 w-3.5 text-brand-500" />~{restaurant.estimated_eta_minutes} min
            </span>
          ) : null}
          {restaurant.price_band != null ? (
            <span>{"₹".repeat(Math.min(4, Math.max(1, restaurant.price_band)))}</span>
          ) : null}
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          size="sm"
          className="h-8 text-xs"
          disabled={disabled || restaurant.is_open === false}
          onClick={() => onViewMenu(`Show me the menu for ${restaurant.name}`)}
        >
          <UtensilsCrossed className="h-3.5 w-3.5" />
          View Menu
        </Button>
        <Button asChild type="button" size="sm" variant="outline" className="h-8 text-xs">
          <Link to={`/restaurants/${encodeURIComponent(restaurant.id)}`}>Explore Restaurant</Link>
        </Button>
      </div>
    </div>
  );
}

function CompactDishCard({
  dish,
  onAdd,
  busyDishId,
  disabled,
}: {
  dish: StructuredDish;
  onAdd: (dish: StructuredDish) => void;
  busyDishId: string | null;
  disabled: boolean;
}) {
  const diet = dietBadge(dish.veg_type);
  const spice = spiceText(dish.spice_level);
  const allergen = formatAllergenNotice(dish.allergens);
  const canOrder = dish.is_available !== false && Boolean(dish.id);
  const isBusy = busyDishId === dish.id;

  return (
    <div className="flex flex-col justify-between gap-2.5 rounded-2xl border border-line bg-surface p-3.5 shadow-sm">
      <div className="space-y-1.5">
        <div className="flex items-start justify-between gap-2">
          <h5 className="text-sm font-semibold text-ink leading-snug">{dish.name}</h5>
          {dish.price_inr != null ? (
            <span className="shrink-0 text-sm font-bold text-ink">{formatInr(dish.price_inr)}</span>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge variant={diet.variant} className="text-[10px]">
            {diet.label}
          </Badge>
          {dish.jain_friendly === true ? (
            <Badge variant="success" className="text-[10px]">
              Jain-friendly
            </Badge>
          ) : null}
          {dish.is_available === false ? (
            <Badge variant="danger" className="text-[10px]">
              Unavailable
            </Badge>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-ink-muted">
          {spice ? (
            <span className="inline-flex items-center gap-1">
              <Flame className="h-3 w-3 text-brand-500" />
              {spice}
            </span>
          ) : null}
          {dish.rating != null ? (
            <span className="inline-flex items-center gap-1">
              <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
              {Number(dish.rating).toFixed(1)}
            </span>
          ) : null}
          {dish.prep_minutes != null ? (
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3 w-3" />~{dish.prep_minutes} min
            </span>
          ) : null}
        </div>
        <p
          className={
            allergen.tone === "danger"
              ? "text-[11px] font-medium text-danger"
              : allergen.tone === "warning"
                ? "text-[11px] font-medium text-amber-800"
                : "text-[11px] text-ink-muted"
          }
        >
          {allergen.text}
        </p>
      </div>

      <Button
        type="button"
        size="sm"
        variant={canOrder ? "default" : "outline"}
        className="h-8 w-full text-xs"
        disabled={!canOrder || disabled || isBusy}
        onClick={() => onAdd(dish)}
      >
        <Plus className="h-3.5 w-3.5" />
        {dish.is_available === false ? "Unavailable" : isBusy ? "Adding..." : "Add to Cart"}
      </Button>
    </div>
  );
}

function DishDetailView({
  dish,
  restaurant,
  similar,
  onAdd,
  onSendMessage,
  busyDishId,
  disabled,
}: {
  dish: StructuredDish;
  restaurant?: StructuredRestaurant | null;
  similar: StructuredDish[];
  onAdd: (dish: StructuredDish) => void;
  onSendMessage: (text: string) => void;
  busyDishId: string | null;
  disabled: boolean;
}) {
  const diet = dietBadge(dish.veg_type);
  const spice = spiceText(dish.spice_level);
  const allergen = formatAllergenNotice(dish.allergens);
  const canOrder = dish.is_available !== false && Boolean(dish.id);
  const isBusy = busyDishId === dish.id;
  const rName = dish.restaurant_name || restaurant?.name;
  const rId = dish.restaurant_id || restaurant?.id;

  return (
    <div className="mt-2.5 space-y-3">
      <div className="rounded-2xl border border-line bg-surface p-4 shadow-soft space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <h4 className="text-base font-bold text-ink">{dish.name}</h4>
            <p className="mt-0.5 text-xs text-ink-muted">
              {[rName, diet.label, dish.jain_friendly === true ? "Jain-friendly" : null]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          {dish.price_inr != null ? (
            <span className="text-xl font-bold text-ink">{formatInr(dish.price_inr)}</span>
          ) : null}
        </div>

        <dl className="grid grid-cols-1 gap-2 rounded-xl bg-cream/50 p-3 text-xs sm:grid-cols-2">
          {spice ? (
            <div>
              <dt className="text-ink-subtle">Spice level</dt>
              <dd className="font-medium text-ink">{spice}</dd>
            </div>
          ) : null}
          {dish.prep_minutes != null ? (
            <div>
              <dt className="text-ink-subtle">Preparation time</dt>
              <dd className="font-medium text-ink">Approximately {dish.prep_minutes} minutes</dd>
            </div>
          ) : null}
          {dish.rating != null ? (
            <div>
              <dt className="text-ink-subtle">Customer rating</dt>
              <dd className="font-medium text-ink">{Number(dish.rating).toFixed(1)}/5</dd>
            </div>
          ) : null}
          <div>
            <dt className="text-ink-subtle">Availability</dt>
            <dd className={dish.is_available === false ? "font-medium text-danger" : "font-medium text-success"}>
              {dish.is_available === false ? "Currently unavailable" : dish.is_available === true ? "Available" : "Check availability"}
            </dd>
          </div>
          <div>
            <dt className="text-ink-subtle">Dietary type</dt>
            <dd className="font-medium text-ink">{diet.label}</dd>
          </div>
          <div>
            <dt className="text-ink-subtle">Jain-friendly</dt>
            <dd className="font-medium text-ink">
              {dish.jain_friendly === true ? "Yes" : dish.jain_friendly === false ? "No" : "Not specified"}
            </dd>
          </div>
        </dl>

        <div
          className={
            allergen.tone === "danger"
              ? "flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-danger"
              : allergen.tone === "warning"
                ? "flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
                : "flex items-start gap-2 rounded-xl border border-line bg-cream/40 px-3 py-2 text-xs text-ink-muted"
          }
        >
          <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
          <span>
            <strong>Allergen information:</strong> {allergen.text}
          </span>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            size="sm"
            disabled={!canOrder || disabled || isBusy}
            onClick={() => onAdd(dish)}
          >
            <ShoppingBag className="h-3.5 w-3.5" />
            {dish.is_available === false ? "Unavailable" : isBusy ? "Adding..." : "Add to Cart"}
          </Button>
          {rId ? (
            <Button asChild type="button" size="sm" variant="outline">
              <Link to={`/restaurants/${encodeURIComponent(rId)}`}>View Full Menu</Link>
            </Button>
          ) : null}
          <Button
            type="button"
            size="sm"
            variant="secondary"
            disabled={disabled}
            onClick={() => onSendMessage(`Find dishes similar to ${dish.name}`)}
          >
            <Sparkles className="h-3.5 w-3.5" />
            Find Similar Dishes
          </Button>
        </div>
      </div>

      {similar.length > 0 ? (
        <div className="space-y-2">
          <p className="text-xs font-semibold text-ink-muted">Similar dishes you might like</p>
          <div className="grid gap-2.5 sm:grid-cols-2">
            {similar.map((d) => (
              <CompactDishCard
                key={d.id}
                dish={d}
                onAdd={onAdd}
                busyDishId={busyDishId}
                disabled={disabled}
              />
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

function CartSummaryView({
  cart,
  onUpdateQty,
  onRemove,
  onPreviewOrder,
  disabled,
}: {
  cart: StructuredCart;
  onUpdateQty: (itemId: string, qty: number) => void;
  onRemove: (itemId: string) => void;
  onPreviewOrder: () => void;
  disabled: boolean;
}) {
  if (!cart.items || cart.items.length === 0) {
    return null;
  }
  return (
    <div className="mt-2.5 rounded-2xl border border-line bg-surface p-4 shadow-soft space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h4 className="text-sm font-bold text-ink">Your cart</h4>
          {cart.restaurant_name ? (
            <p className="text-xs text-ink-muted">{cart.restaurant_name}</p>
          ) : null}
        </div>
        <span className="text-base font-bold text-ink">{formatInr(cart.final_total_inr)}</span>
      </div>

      <ul className="divide-y divide-line rounded-xl border border-line bg-cream/30 px-3">
        {cart.items.map((item) => (
          <li key={item.cart_item_id || item.dish_id} className="flex items-center justify-between gap-2 py-2.5 text-xs">
            <div className="min-w-0">
              <p className="truncate font-semibold text-ink">{item.dish_name}</p>
              <p className="text-ink-muted">{formatInr(item.line_total_inr)}</p>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              <button
                type="button"
                aria-label={`Decrease quantity of ${item.dish_name}`}
                disabled={disabled || item.quantity <= 1}
                onClick={() => onUpdateQty(item.cart_item_id, item.quantity - 1)}
                className="flex h-7 w-7 items-center justify-center rounded-lg border border-line bg-surface text-ink hover:bg-cream disabled:opacity-40"
              >
                <Minus className="h-3 w-3" />
              </button>
              <span className="w-5 text-center font-semibold text-ink">{item.quantity}</span>
              <button
                type="button"
                aria-label={`Increase quantity of ${item.dish_name}`}
                disabled={disabled}
                onClick={() => onUpdateQty(item.cart_item_id, item.quantity + 1)}
                className="flex h-7 w-7 items-center justify-center rounded-lg border border-line bg-surface text-ink hover:bg-cream disabled:opacity-40"
              >
                <Plus className="h-3 w-3" />
              </button>
              <button
                type="button"
                aria-label={`Remove ${item.dish_name}`}
                disabled={disabled}
                onClick={() => onRemove(item.cart_item_id)}
                className="ml-1 flex h-7 w-7 items-center justify-center rounded-lg text-ink-muted hover:bg-red-50 hover:text-danger disabled:opacity-40"
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          </li>
        ))}
      </ul>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted">
        <span>
          Subtotal {formatInr(cart.subtotal_inr)} · Delivery {formatInr(cart.delivery_fee_inr)}
        </span>
        <Button type="button" size="sm" disabled={disabled} onClick={onPreviewOrder}>
          Preview Order
        </Button>
      </div>
    </div>
  );
}

export function OrderStatusCard({
  order,
  onRefresh,
  disabled,
}: {
  order: StructuredOrder;
  onRefresh: () => void;
  disabled: boolean;
}) {
  const initialStatus = order.status || "PLACED";
  const shouldStream = Boolean(order.order_id) && !isTerminalOrderStatus(initialStatus);
  const tracking = useOrderLiveTracking(order.order_id, initialStatus, {
    enabled: shouldStream,
  });

  const currentStatus = (tracking.status || initialStatus).toUpperCase();
  const statusText = currentStatus.replace(/_/g, " ");
  const isCancelled = currentStatus === "CANCELLED";
  const etaMinutes = tracking.liveEvent?.eta_minutes ?? order.eta_minutes;
  const connLabel =
    tracking.connectionState === "live"
      ? "Live"
      : tracking.connectionState === "reconnecting"
        ? "Reconnecting"
        : tracking.connectionState === "fallback"
          ? "REST fallback"
          : tracking.connectionState === "completed"
            ? "Completed"
            : "Connecting";

  return (
    <div
      className="mt-2.5 rounded-2xl border border-line bg-surface p-4 shadow-soft space-y-3"
      data-testid="chat-order-status-card"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          {isCancelled ? (
            <XCircle className="h-4 w-4 text-danger" />
          ) : (
            <CheckCircle2 className="h-4 w-4 text-success" />
          )}
          <div>
            <h4 className="text-sm font-bold text-ink">
              {order.restaurant_name || "Order update"}
            </h4>
            {order.order_number ? (
              <p className="text-xs text-ink-muted">Order #{order.order_number}</p>
            ) : null}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge variant={isCancelled ? "danger" : "success"} className="capitalize">
            {statusText.toLowerCase()}
          </Badge>
          {order.order_id ? (
            <Badge
              variant={
                tracking.connectionState === "live"
                  ? "success"
                  : tracking.connectionState === "fallback" || tracking.connectionState === "reconnecting"
                    ? "warning"
                    : "neutral"
              }
              className="inline-flex items-center gap-1 text-[10px]"
              data-testid="chat-order-stream-badge"
            >
              {tracking.connectionState === "live" ? (
                <Radio className="h-2.5 w-2.5 animate-pulse" />
              ) : null}
              {connLabel}
            </Badge>
          ) : null}
        </div>
      </div>
      {tracking.liveEvent?.message ? (
        <p className="text-xs font-medium text-ink-muted" data-testid="chat-order-live-message">
          {tracking.liveEvent.message}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-muted">
        {order.total_inr != null ? (
          <span>
            Total: <strong className="text-ink">{formatInr(order.total_inr)}</strong>
          </span>
        ) : null}
        {etaMinutes != null ? <span>ETA: ~{etaMinutes} min</span> : null}
        {tracking.lastUpdatedAt ? (
          <span>Updated: {formatDateTime(tracking.lastUpdatedAt)}</span>
        ) : null}
      </div>
      <div className="flex flex-wrap gap-2">
        {order.order_id ? (
          <Button asChild type="button" size="sm" variant="outline" className="h-8 text-xs">
            <Link to={`/orders/${encodeURIComponent(order.order_id)}`}>View Order Details</Link>
          </Button>
        ) : null}
        <Button type="button" size="sm" variant="secondary" className="h-8 text-xs" disabled={disabled} onClick={onRefresh}>
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh Status
        </Button>
      </div>
    </div>
  );
}

export function FoodResponseCards({
  responseType,
  data,
  busyDishId,
  disabled,
  onAddToCart,
  onUpdateCartQty,
  onRemoveCartItem,
  onPreviewOrder,
  onSendMessage,
}: {
  responseType?: string;
  data?: StructuredResponseData | null;
  busyDishId: string | null;
  disabled: boolean;
  onAddToCart: (dish: StructuredDish) => void;
  onUpdateCartQty: (itemId: string, qty: number) => void;
  onRemoveCartItem: (itemId: string) => void;
  onPreviewOrder: () => void;
  onSendMessage: (text: string) => void;
}) {
  if (!data) return null;

  if (responseType === "dish_detail" && data.dish) {
    return (
      <DishDetailView
        dish={data.dish}
        restaurant={data.restaurant}
        similar={data.similar_dishes || []}
        onAdd={onAddToCart}
        onSendMessage={onSendMessage}
        busyDishId={busyDishId}
        disabled={disabled}
      />
    );
  }

  if (responseType === "menu" && Array.isArray(data.dishes) && data.dishes.length > 0) {
    return (
      <div className="mt-2.5 space-y-2.5">
        {data.restaurant ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-cream/60 px-3 py-2 text-xs">
            <div className="min-w-0">
              <strong className="text-ink">{data.restaurant.name}</strong>
              {data.restaurant.cuisine ? (
                <span className="text-ink-muted"> · {data.restaurant.cuisine}</span>
              ) : null}
            </div>
            <Button asChild type="button" size="sm" variant="outline" className="h-7 px-2.5 text-[11px]">
              <Link to={`/restaurants/${encodeURIComponent(data.restaurant.id)}`}>View Full Menu</Link>
            </Button>
          </div>
        ) : null}
        <div className="grid gap-2.5 sm:grid-cols-2">
          {data.dishes.map((dish) => (
            <CompactDishCard
              key={dish.id}
              dish={dish}
              onAdd={onAddToCart}
              busyDishId={busyDishId}
              disabled={disabled}
            />
          ))}
        </div>
      </div>
    );
  }

  if (
    responseType === "restaurant_list" &&
    Array.isArray(data.restaurants) &&
    data.restaurants.length > 0
  ) {
    return (
      <div className="mt-2.5 grid gap-2.5 sm:grid-cols-2">
        {data.restaurants.map((rest) => (
          <RestaurantCard
            key={rest.id}
            restaurant={rest}
            onViewMenu={onSendMessage}
            disabled={disabled}
          />
        ))}
      </div>
    );
  }

  if (responseType === "cart_summary" && data.cart) {
    return (
      <CartSummaryView
        cart={data.cart}
        onUpdateQty={onUpdateCartQty}
        onRemove={onRemoveCartItem}
        onPreviewOrder={onPreviewOrder}
        disabled={disabled}
      />
    );
  }

  if (
    (responseType === "order_placed" ||
      responseType === "order_tracking" ||
      responseType === "order_cancelled") &&
    data.order
  ) {
    return (
      <OrderStatusCard
        order={data.order}
        onRefresh={() => onSendMessage("refresh my order status")}
        disabled={disabled}
      />
    );
  }

  return null;
}
