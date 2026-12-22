import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  Info,
  Loader2,
  MapPin,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { AppHeader } from "@/components/layout/AppHeader";
import { ErrorState } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { CANCELLABLE_ORDER_STATUSES, ordersApi } from "@/lib/api/orders";
import { ApiClientError } from "@/lib/api/client";
import { cn, formatDateTime, formatInr } from "@/lib/utils";
import { orderStatusLabel, orderStatusVariant } from "./OrdersPage";
import type { OrderStatus } from "@/types/api";

const LIFECYCLE_STEPS: OrderStatus[] = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
];

export function OrderDetailPage() {
  const { orderId = "" } = useParams();
  const qc = useQueryClient();
  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState("");

  const query = useQuery({
    queryKey: ["order", orderId],
    queryFn: () => ordersApi.getById(orderId),
    enabled: Boolean(orderId),
    refetchInterval: (q) => {
      const st = q.state.data?.status;
      if (!st || st === "DELIVERED" || st === "CANCELLED") return false;
      return 5_000;
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => ordersApi.cancel(orderId, cancelReason.trim() || undefined),
    onSuccess: (updated) => {
      qc.setQueryData(["order", orderId], updated);
      qc.invalidateQueries({ queryKey: ["orders"] });
      setCancelOpen(false);
      setCancelReason("");
      toast.success("Order cancelled");
    },
    onError: (err) => {
      toast.error(err instanceof ApiClientError ? err.message : "Could not cancel order.");
    },
  });

  const order = query.data;
  const activeStepIdx = order ? LIFECYCLE_STEPS.indexOf(order.status) : -1;
  const canCancel = order ? CANCELLABLE_ORDER_STATUSES.has(order.status) : false;

  return (
    <div className="min-h-screen bg-cream">
      <AppHeader />
      <main className="mx-auto max-w-4xl px-4 py-8 sm:px-6 space-y-6">
        <Button asChild variant="ghost" size="sm">
          <Link to="/orders">
            <ArrowLeft className="h-4 w-4" />
            Back to orders
          </Link>
        </Button>

        {query.isLoading ? (
          <div className="space-y-4">
            <Skeleton className="h-32 w-full rounded-2xl" />
            <Skeleton className="h-48 w-full rounded-2xl" />
          </div>
        ) : query.isError || !order ? (
          <ErrorState
            message={query.error instanceof Error ? query.error.message : "Order not found."}
            onRetry={() => query.refetch()}
          />
        ) : (
          <>
            <Card className="border-line">
              <CardContent className="p-6 space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <h1 className="text-2xl font-bold tracking-tight text-ink">
                        {order.order_number}
                      </h1>
                      <Badge variant={orderStatusVariant(order.status)}>
                        {orderStatusLabel(order.status)}
                      </Badge>
                    </div>
                    <p className="text-sm font-medium text-ink">{order.restaurant_name}</p>
                    <p className="text-xs text-ink-muted">
                      Placed {formatDateTime(order.created_at)}
                    </p>
                  </div>

                  {canCancel ? (
                    <Button variant="outline" className="text-danger border-red-200 hover:bg-red-50" onClick={() => setCancelOpen(true)}>
                      <XCircle className="h-4 w-4" />
                      Cancel order
                    </Button>
                  ) : null}
                </div>

                {/* Lifecycle stepper */}
                {order.status === "CANCELLED" ? (
                  <div className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-danger">
                    <XCircle className="h-5 w-5 shrink-0 mt-0.5" />
                    <div>
                      <p className="font-semibold">This order was cancelled.</p>
                      <p className="mt-0.5 text-xs text-red-700">
                        {order.cancellation_reason || "Cancelled by user."}
                        {order.cancelled_at ? ` · ${formatDateTime(order.cancelled_at)}` : ""}
                      </p>
                    </div>
                  </div>
                ) : (
                  <ol className="grid grid-cols-2 gap-3 sm:grid-cols-5" aria-label="Order status timeline">
                    {LIFECYCLE_STEPS.map((step, idx) => {
                      const done = activeStepIdx >= idx;
                      const current = activeStepIdx === idx;
                      return (
                        <li
                          key={step}
                          className={cn(
                            "rounded-xl border p-3 text-center transition-colors",
                            current
                              ? "border-brand-500 bg-brand-50"
                              : done
                                ? "border-green-200 bg-green-50/70"
                                : "border-line bg-cream/50",
                          )}
                        >
                          <div className="mx-auto mb-1.5 flex h-7 w-7 items-center justify-center rounded-full">
                            {done ? (
                              <CheckCircle2
                                className={cn(
                                  "h-5 w-5",
                                  current ? "text-brand-600" : "text-success",
                                )}
                              />
                            ) : (
                              <Clock className="h-4 w-4 text-ink-subtle" />
                            )}
                          </div>
                          <span
                            className={cn(
                              "block text-[11px] font-semibold",
                              done ? "text-ink" : "text-ink-subtle",
                            )}
                          >
                            {orderStatusLabel(step)}
                          </span>
                        </li>
                      );
                    })}
                  </ol>
                )}

                <div className="flex flex-wrap items-center gap-2 rounded-xl bg-cream/70 px-3.5 py-2.5 text-xs text-ink-muted">
                  <Info className="h-4 w-4 shrink-0 text-brand-500" />
                  <span>
                    Status refreshes automatically every 5 seconds while active. Live GPS map tracking is not provided because no courier GPS telemetry exists.
                  </span>
                </div>
              </CardContent>
            </Card>

            <div className="grid gap-6 md:grid-cols-2">
              <Card className="border-line">
                <CardHeader>
                  <CardTitle>Order items</CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  <ul className="divide-y divide-line">
                    {order.items.map((item) => (
                      <li key={item.id} className="flex justify-between gap-3 py-2.5 text-sm">
                        <span>
                          <strong>{item.quantity}×</strong> {item.dish_name_snapshot}
                        </span>
                        <span className="font-semibold text-ink">
                          {formatInr(item.total_price)}
                        </span>
                      </li>
                    ))}
                  </ul>
                  <div className="space-y-1 border-t border-line pt-3 text-xs">
                    <div className="flex justify-between text-ink-muted">
                      <span>Subtotal</span>
                      <span>{formatInr(order.subtotal)}</span>
                    </div>
                    <div className="flex justify-between text-ink-muted">
                      <span>Delivery fee</span>
                      <span>{formatInr(order.delivery_fee)}</span>
                    </div>
                    <div className="flex justify-between text-ink-muted">
                      <span>Service fee</span>
                      <span>{formatInr(order.service_fee)}</span>
                    </div>
                    <div className="flex justify-between pt-1.5 text-sm font-bold text-ink">
                      <span>Total paid</span>
                      <span>{formatInr(order.total_amount)}</span>
                    </div>
                  </div>
                  <div className="flex items-start gap-2 rounded-xl bg-cream/60 p-3 text-xs text-ink-muted">
                    <MapPin className="h-4 w-4 shrink-0 text-brand-500 mt-0.5" />
                    <span>{order.delivery_address}</span>
                  </div>
                </CardContent>
              </Card>

              <Card className="border-line">
                <CardHeader>
                  <CardTitle>Status history</CardTitle>
                </CardHeader>
                <CardContent>
                  <ol className="space-y-3">
                    {order.status_history.map((ev) => (
                      <li key={ev.id} className="flex items-start justify-between gap-3 border-b border-line pb-2.5 last:border-b-0 last:pb-0 text-xs">
                        <div>
                          <p className="font-semibold text-ink">{ev.new_status.replace(/_/g, " ")}</p>
                          {ev.description ? (
                            <p className="mt-0.5 text-ink-muted">{ev.description}</p>
                          ) : null}
                          <p className="mt-0.5 text-[10px] text-ink-subtle capitalize">
                            Actor: {ev.actor}
                          </p>
                        </div>
                        <span className="shrink-0 text-[11px] text-ink-subtle">
                          {formatDateTime(ev.changed_at)}
                        </span>
                      </li>
                    ))}
                  </ol>
                </CardContent>
              </Card>
            </div>
          </>
        )}

        <Dialog open={cancelOpen} onOpenChange={setCancelOpen}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Cancel this order?</DialogTitle>
              <DialogDescription>
                Orders can be cancelled before they move to OUT FOR DELIVERY.
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="cancel-reason">Reason (optional)</Label>
                <Input
                  id="cancel-reason"
                  value={cancelReason}
                  onChange={(e) => setCancelReason(e.target.value)}
                  maxLength={300}
                  placeholder="Changed my mind"
                />
              </div>
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setCancelOpen(false)}>
                  Keep order
                </Button>
                <Button
                  variant="destructive"
                  onClick={() => cancelMutation.mutate()}
                  disabled={cancelMutation.isPending}
                >
                  {cancelMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  Confirm cancellation
                </Button>
              </div>
            </div>
          </DialogContent>
        </Dialog>
      </main>
    </div>
  );
}
