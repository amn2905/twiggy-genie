import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Clock, Package } from "lucide-react";
import { AppHeader } from "@/components/layout/AppHeader";
import { EmptyState, ErrorState } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ordersApi } from "@/lib/api/orders";
import { formatDateTime, formatInr } from "@/lib/utils";
import type { OrderStatus } from "@/types/api";

export function orderStatusVariant(status: OrderStatus) {
  switch (status) {
    case "DELIVERED":
      return "success" as const;
    case "CANCELLED":
      return "danger" as const;
    case "OUT_FOR_DELIVERY":
      return "info" as const;
    case "PREPARING":
    case "ACCEPTED":
      return "warning" as const;
    default:
      return "default" as const;
  }
}

export function orderStatusLabel(status: OrderStatus): string {
  return status.replace(/_/g, " ");
}

export function OrdersPage() {
  const query = useQuery({
    queryKey: ["orders"],
    queryFn: ordersApi.list,
    refetchInterval: 10_000,
  });

  const orders = query.data ?? [];

  return (
    <div className="min-h-screen bg-cream">
      <AppHeader />
      <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6 space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">
              Your orders
            </h1>
            <p className="mt-1 text-sm text-ink-muted">
              Track live order progression and view past order snapshots.
            </p>
          </div>
          <Button asChild size="sm">
            <Link to="/restaurants">Order food</Link>
          </Button>
        </div>

        {query.isLoading ? (
          <div className="space-y-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-24 w-full rounded-2xl" />
            ))}
          </div>
        ) : query.isError ? (
          <ErrorState
            message={query.error instanceof Error ? query.error.message : "Could not load orders."}
            onRetry={() => query.refetch()}
          />
        ) : orders.length === 0 ? (
          <EmptyState
            icon={<Package className="h-6 w-6" />}
            title="No orders yet"
            description="Once you confirm an order through Genie, you can track every step right here."
            action={
              <Button asChild>
                <Link to="/genie">Open Genie</Link>
              </Button>
            }
          />
        ) : (
          <div className="space-y-3">
            {orders.map((order) => (
              <Link key={order.id} to={`/orders/${order.id}`} className="block group">
                <Card className="border-line transition-all group-hover:border-brand-300 group-hover:shadow-card">
                  <CardContent className="p-5 flex flex-wrap items-center justify-between gap-4">
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-bold text-ink">{order.order_number}</span>
                        <Badge variant={orderStatusVariant(order.status)}>
                          {orderStatusLabel(order.status)}
                        </Badge>
                      </div>
                      <p className="text-sm font-medium text-ink">{order.restaurant_name}</p>
                      <div className="flex flex-wrap items-center gap-3 text-xs text-ink-muted">
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3.5 w-3.5" />
                          {formatDateTime(order.created_at)}
                        </span>
                        {order.budget_override_used ? (
                          <Badge variant="neutral">Budget override</Badge>
                        ) : null}
                        {order.high_value_confirmed ? (
                          <Badge variant="neutral">High-value confirmed</Badge>
                        ) : null}
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      <div className="text-right">
                        <p className="text-base font-bold text-ink">{formatInr(order.total_amount)}</p>
                        {order.eta_minutes ? (
                          <p className="text-xs text-ink-muted">ETA ~{order.eta_minutes} min</p>
                        ) : null}
                      </div>
                      <ChevronRight className="h-5 w-5 text-ink-subtle group-hover:text-brand-600" />
                    </div>
                  </CardContent>
                </Card>
              </Link>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
