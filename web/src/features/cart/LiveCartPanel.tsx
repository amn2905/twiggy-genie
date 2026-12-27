import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Clock,
  Minus,
  Plus,
  ShoppingBag,
  Sparkles,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { cartApi } from "@/lib/api/restaurants";
import { ApiClientError } from "@/lib/api/client";
import { useGenieStore } from "@/stores/genieStore";
import { useAuthStore } from "@/stores/authStore";
import { formatInr } from "@/lib/utils";

export function LiveCartPanel({
  onRequestPreview,
  disablePreview = false,
}: {
  onRequestPreview?: () => void;
  disablePreview?: boolean;
}) {
  const qc = useQueryClient();
  const activePreview = useGenieStore((s) => s.activePreview);
  const setCartStaleNotice = useGenieStore((s) => s.setCartStaleNotice);
  const [confirmClearOpen, setConfirmClearOpen] = useState(false);

  const user = useAuthStore((s) => s.user);
  const cartQuery = useQuery({
    queryKey: ["cart"],
    queryFn: cartApi.get,
    enabled: Boolean(user),
  });

  const markPreviewStaleIfNeeded = () => {
    if (activePreview) setCartStaleNotice(true);
  };

  const updateQtyMutation = useMutation({
    mutationFn: ({ itemId, quantity }: { itemId: string; quantity: number }) =>
      cartApi.updateItem(itemId, quantity),
    onSuccess: (updated) => {
      qc.setQueryData(["cart"], updated);
      markPreviewStaleIfNeeded();
    },
    onError: (err) => {
      toast.error(err instanceof ApiClientError ? err.message : "Could not update quantity.");
    },
  });

  const removeMutation = useMutation({
    mutationFn: (itemId: string) => cartApi.removeItem(itemId),
    onSuccess: (updated) => {
      qc.setQueryData(["cart"], updated);
      markPreviewStaleIfNeeded();
      toast.success("Item removed from cart");
    },
    onError: (err) => {
      toast.error(err instanceof ApiClientError ? err.message : "Could not remove item.");
    },
  });

  const clearMutation = useMutation({
    mutationFn: () => cartApi.clear(),
    onSuccess: (updated) => {
      qc.setQueryData(["cart"], updated);
      markPreviewStaleIfNeeded();
      setConfirmClearOpen(false);
      toast.success("Cart cleared");
    },
    onError: (err) => {
      toast.error(err instanceof ApiClientError ? err.message : "Could not clear cart.");
    },
  });

  const isMutating =
    updateQtyMutation.isPending || removeMutation.isPending || clearMutation.isPending;

  if (cartQuery.isLoading) {
    return (
      <div className="space-y-3 p-4">
        <Skeleton className="h-6 w-32" />
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-24 w-full" />
      </div>
    );
  }

  if (cartQuery.isError) {
    return (
      <div className="p-4">
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-center text-sm text-ink">
          <p className="font-medium text-danger">Unable to load cart</p>
          <p className="mt-1 text-xs text-ink-muted">
            {cartQuery.error instanceof Error ? cartQuery.error.message : "Please retry."}
          </p>
          <Button
            variant="outline"
            size="sm"
            className="mt-3"
            onClick={() => cartQuery.refetch()}
          >
            Retry
          </Button>
        </div>
      </div>
    );
  }

  const cart = cartQuery.data;
  const items = cart?.items ?? [];

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-line px-4 py-3.5">
        <div className="flex items-center gap-2">
          <ShoppingBag className="h-4 w-4 text-brand-600" />
          <h2 className="text-sm font-semibold text-ink">Live Cart</h2>
          {items.length > 0 ? (
            <Badge>{items.reduce((sum, i) => sum + i.quantity, 0)}</Badge>
          ) : null}
        </div>
        {items.length > 0 ? (
          <Button
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-xs text-ink-muted hover:text-danger"
            onClick={() => setConfirmClearOpen(true)}
            disabled={isMutating}
          >
            <Trash2 className="h-3.5 w-3.5" />
            Clear
          </Button>
        ) : null}
      </div>

      {items.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center px-6 py-10 text-center">
          <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-50 text-brand-500">
            <ShoppingBag className="h-6 w-6" />
          </div>
          <p className="text-sm font-semibold text-ink">Your cart is empty</p>
          <p className="mt-1 text-xs text-ink-muted leading-relaxed">
            Ask Genie for recommendations or browse restaurants to add dietary-checked dishes.
          </p>
        </div>
      ) : (
        <>
          {cart?.restaurant ? (
            <div className="border-b border-line bg-cream/60 px-4 py-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-sm font-semibold text-ink">{cart.restaurant.name}</p>
                  <p className="text-xs text-ink-muted">
                    {cart.restaurant.city} · {cart.restaurant.cuisine}
                  </p>
                </div>
                <Badge variant={cart.restaurant.is_open ? "success" : "danger"}>
                  {cart.restaurant.is_open ? "Open" : "Closed"}
                </Badge>
              </div>
              {cart.estimated_eta_minutes ? (
                <div className="mt-2 inline-flex items-center gap-1 text-xs text-ink-muted">
                  <Clock className="h-3.5 w-3.5 text-brand-500" />
                  Estimated delivery: ~{cart.estimated_eta_minutes} min
                </div>
              ) : null}
            </div>
          ) : null}

          <div className="flex-1 space-y-3 overflow-y-auto px-4 py-3">
            {items.map((item) => (
              <div
                key={item.id}
                className="rounded-xl border border-line bg-surface p-3 space-y-2"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-ink">{item.dish_name}</p>
                    <p className="text-xs text-ink-muted">{formatInr(item.unit_price)} each</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => removeMutation.mutate(item.id)}
                    disabled={isMutating}
                    className="rounded-lg p-1 text-ink-subtle hover:bg-red-50 hover:text-danger disabled:opacity-40"
                    aria-label={`Remove ${item.dish_name}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>

                <div className="flex items-center justify-between">
                  <div className="inline-flex items-center rounded-lg border border-line bg-cream/60">
                    <button
                      type="button"
                      className="px-2 py-1 text-ink-muted hover:text-ink disabled:opacity-40"
                      disabled={isMutating}
                      aria-label={`Decrease quantity of ${item.dish_name}`}
                      onClick={() => {
                        if (item.quantity <= 1) {
                          removeMutation.mutate(item.id);
                        } else {
                          updateQtyMutation.mutate({
                            itemId: item.id,
                            quantity: item.quantity - 1,
                          });
                        }
                      }}
                    >
                      <Minus className="h-3.5 w-3.5" />
                    </button>
                    <span className="min-w-[1.75rem] text-center text-xs font-semibold text-ink">
                      {item.quantity}
                    </span>
                    <button
                      type="button"
                      className="px-2 py-1 text-ink-muted hover:text-ink disabled:opacity-40"
                      disabled={isMutating || item.quantity >= 50}
                      aria-label={`Increase quantity of ${item.dish_name}`}
                      onClick={() =>
                        updateQtyMutation.mutate({
                          itemId: item.id,
                          quantity: item.quantity + 1,
                        })
                      }
                    >
                      <Plus className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <span className="text-sm font-semibold text-ink">
                    {formatInr(item.line_total)}
                  </span>
                </div>
              </div>
            ))}
          </div>

          <div className="border-t border-line bg-surface p-4 space-y-3">
            {(cart?.requires_budget_override || cart?.requires_high_value_confirm) ? (
              <div className="space-y-1.5">
                {cart.requires_budget_override ? (
                  <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                    <AlertTriangle className="h-4 w-4 shrink-0 text-warning mt-0.5" />
                    <span>
                      Exceeds your saved budget ({formatInr(cart.saved_default_budget)}) by{" "}
                      <strong>{formatInr(cart.budget_excess_inr)}</strong>. Explicit approval will be required.
                    </span>
                  </div>
                ) : null}
                {cart.requires_high_value_confirm ? (
                  <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                    <AlertTriangle className="h-4 w-4 shrink-0 text-warning mt-0.5" />
                    <span>
                      Exceeds ₹2,000 high-value threshold. Separate confirmation will be required.
                    </span>
                  </div>
                ) : null}
              </div>
            ) : null}

            <div className="space-y-1.5 text-xs">
              <div className="flex justify-between text-ink-muted">
                <span>Subtotal</span>
                <span>{formatInr(cart?.pricing.subtotal)}</span>
              </div>
              <div className="flex justify-between text-ink-muted">
                <span>Delivery fee</span>
                <span>{formatInr(cart?.pricing.delivery_fee)}</span>
              </div>
              <div className="flex justify-between text-ink-muted">
                <span>Service fee</span>
                <span>{formatInr(cart?.pricing.service_fee)}</span>
              </div>
              <div className="flex justify-between border-t border-line pt-2 text-sm font-bold text-ink">
                <span>Total payable</span>
                <span>{formatInr(cart?.pricing.total_amount)}</span>
              </div>
            </div>

            {onRequestPreview ? (
              <Button
                className="w-full"
                onClick={onRequestPreview}
                disabled={disablePreview || isMutating || cart?.restaurant?.is_open === false}
              >
                <Sparkles className="h-4 w-4" />
                Preview order with Genie
              </Button>
            ) : null}
          </div>
        </>
      )}

      <Dialog open={confirmClearOpen} onOpenChange={setConfirmClearOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Clear your cart?</DialogTitle>
            <DialogDescription>
              This removes all items from your active cart and invalidates any pending order preview.
            </DialogDescription>
          </DialogHeader>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setConfirmClearOpen(false)}>
              Keep items
            </Button>
            <Button
              variant="destructive"
              onClick={() => clearMutation.mutate()}
              disabled={clearMutation.isPending}
            >
              Clear cart
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
