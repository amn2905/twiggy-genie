import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  Clock,
  Flame,
  MapPin,
  Plus,
  ShoppingBag,
  Sparkles,
  Star,
  UtensilsCrossed,
} from "lucide-react";
import { toast } from "sonner";
import { AppHeader } from "@/components/layout/AppHeader";
import { EmptyState, ErrorState } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cartApi, restaurantsApi } from "@/lib/api/restaurants";
import { ApiClientError } from "@/lib/api/client";
import {
  allergenLabel,
  dietLabel,
  formatInr,
  formatRating,
  priceBandLabel,
} from "@/lib/utils";
import type { DishResponse } from "@/types/api";

function spiceLabel(level: number | null): string {
  if (level === null) return "Spice unknown";
  if (level === 0) return "No spice";
  if (level <= 2) return `Mild (${level}/5)`;
  if (level === 3) return `Medium (${level}/5)`;
  return `Spicy (${level}/5)`;
}

function vegBadgeVariant(vegType: DishResponse["veg_type"]) {
  if (vegType === "veg") return "success" as const;
  if (vegType === "egg") return "warning" as const;
  if (vegType === "nonveg") return "danger" as const;
  return "neutral" as const;
}

export function RestaurantMenuPage() {
  const { restaurantId = "" } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [vegFilter, setVegFilter] = useState<"all" | "veg" | "egg" | "nonveg">("all");
  const [jainOnly, setJainOnly] = useState(false);

  const menuQuery = useQuery({
    queryKey: ["restaurant-menu", restaurantId, vegFilter, jainOnly],
    queryFn: () =>
      restaurantsApi.getMenu(restaurantId, {
        veg_type: vegFilter === "all" ? undefined : vegFilter,
        jain_friendly: jainOnly ? true : undefined,
        page_size: 100,
      }),
    enabled: Boolean(restaurantId),
  });

  const addMutation = useMutation({
    mutationFn: (dishId: string) => cartApi.addItem(dishId, 1),
    onSuccess: (updated) => {
      qc.setQueryData(["cart"], updated);
      toast.success("Added to cart");
    },
    onError: (err) => {
      const msg =
        err instanceof ApiClientError
          ? err.message
          : "Unable to add this dish to your cart.";
      toast.error(msg, { duration: 5000 });
    },
  });

  const restaurant = menuQuery.data?.restaurant;
  const dishes = menuQuery.data?.items ?? [];

  return (
    <div className="min-h-screen bg-cream">
      <AppHeader />
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button asChild variant="ghost" size="sm">
            <Link to="/restaurants">
              <ArrowLeft className="h-4 w-4" />
              Back to restaurants
            </Link>
          </Button>
          <Button variant="secondary" size="sm" onClick={() => navigate("/genie")}>
            <Sparkles className="h-4 w-4" />
            Review & order with Genie
          </Button>
        </div>

        {menuQuery.isLoading ? (
          <div className="space-y-4">
            <Skeleton className="h-32 w-full rounded-2xl" />
            <div className="grid gap-4 md:grid-cols-2">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-40 w-full rounded-2xl" />
              ))}
            </div>
          </div>
        ) : menuQuery.isError || !restaurant ? (
          <ErrorState
            message={
              menuQuery.error instanceof Error
                ? menuQuery.error.message
                : "Could not load this restaurant menu."
            }
            onRetry={() => menuQuery.refetch()}
          />
        ) : (
          <>
            <Card className="border-line">
              <CardContent className="p-6 flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-2 max-w-2xl">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">
                      {restaurant.name}
                    </h1>
                    <Badge variant={restaurant.is_open ? "success" : "danger"}>
                      {restaurant.is_open ? "Open for orders" : "Currently closed"}
                    </Badge>
                  </div>
                  <div className="flex flex-wrap items-center gap-4 text-sm text-ink-muted">
                    <span>{restaurant.cuisine}</span>
                    <span className="inline-flex items-center gap-1 font-semibold text-ink">
                      <Star className="h-4 w-4 fill-amber-400 text-amber-400" />
                      {formatRating(restaurant.rating)}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="h-4 w-4 text-brand-500" />
                      {restaurant.city}
                    </span>
                    <span>{priceBandLabel(restaurant.price_band)}</span>
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-4 w-4 text-brand-500" />
                      {restaurant.open_hours}
                    </span>
                  </div>
                </div>
                {!restaurant.is_open ? (
                  <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-xs font-medium text-danger">
                    <AlertTriangle className="h-4 w-4 shrink-0" />
                    Ordering is disabled while this restaurant is closed.
                  </div>
                ) : null}
              </CardContent>
            </Card>

            {/* Menu filter bar */}
            <div className="flex flex-wrap items-center gap-2">
              {(["all", "veg", "egg", "nonveg"] as const).map((val) => (
                <button
                  key={val}
                  type="button"
                  onClick={() => setVegFilter(val)}
                  className={`rounded-full border px-3.5 py-1.5 text-xs font-medium transition-colors ${
                    vegFilter === val
                      ? "border-brand-500 bg-brand-50 text-brand-700"
                      : "border-line bg-surface text-ink-muted hover:border-brand-200"
                  }`}
                >
                  {val === "all" ? "All items" : dietLabel(val)}
                </button>
              ))}
              <button
                type="button"
                onClick={() => setJainOnly((p) => !p)}
                className={`rounded-full border px-3.5 py-1.5 text-xs font-medium transition-colors ${
                  jainOnly
                    ? "border-success bg-green-50 text-green-700"
                    : "border-line bg-surface text-ink-muted hover:border-brand-200"
                }`}
              >
                Jain-friendly only
              </button>
            </div>

            {dishes.length === 0 ? (
              <EmptyState
                icon={<UtensilsCrossed className="h-6 w-6" />}
                title="No dishes match this filter"
                description="Try switching back to All items to see the full menu."
                action={
                  <Button
                    variant="outline"
                    onClick={() => {
                      setVegFilter("all");
                      setJainOnly(false);
                    }}
                  >
                    Show all dishes
                  </Button>
                }
              />
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {dishes.map((dish) => (
                  <Card key={dish.id} className="border-line flex flex-col">
                    <CardContent className="flex flex-1 gap-4 p-5">
                      {/* Honest placeholder tile (no fabricated dish photographs) */}
                      <div
                        className="hidden h-20 w-20 shrink-0 items-center justify-center rounded-2xl bg-cream border border-line text-brand-400 sm:flex"
                        aria-hidden="true"
                      >
                        <UtensilsCrossed className="h-7 w-7" />
                      </div>
                      <div className="flex flex-1 flex-col justify-between gap-3 min-w-0">
                        <div>
                          <div className="flex items-start justify-between gap-2">
                            <h2 className="text-base font-semibold text-ink">{dish.name}</h2>
                            <span className="shrink-0 text-base font-bold text-ink">
                              {formatInr(dish.price)}
                            </span>
                          </div>

                          <div className="mt-2 flex flex-wrap gap-1.5">
                            <Badge variant={vegBadgeVariant(dish.veg_type)}>
                              {dietLabel(dish.veg_type)}
                            </Badge>
                            {dish.jain_friendly === true ? (
                              <Badge variant="info">Jain-friendly</Badge>
                            ) : dish.jain_friendly === null ? (
                              <Badge variant="warning">Jain status unknown</Badge>
                            ) : null}
                            <Badge variant="neutral">
                              <Flame className="h-3 w-3 text-brand-500" />
                              {spiceLabel(dish.spice_level)}
                            </Badge>
                            <Badge variant="neutral">
                              <Clock className="h-3 w-3" />
                              {dish.prep_minutes} min prep
                            </Badge>
                            <Badge variant="neutral">
                              <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                              {formatRating(dish.rating)}
                            </Badge>
                          </div>

                          <div className="mt-2 text-xs">
                            {dish.allergens === null || !dish.is_allergen_data_known ? (
                              <span className="inline-flex items-center gap-1 rounded-lg bg-amber-50 border border-amber-200 px-2 py-1 text-amber-900">
                                <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-warning" />
                                Allergen information is incomplete (cannot be verified safe)
                              </span>
                            ) : dish.allergens.length > 0 ? (
                              <span className="text-ink-muted">
                                Contains:{" "}
                                <strong className="text-ink">
                                  {dish.allergens.map(allergenLabel).join(", ")}
                                </strong>
                              </span>
                            ) : (
                              <span className="text-green-700">
                                No listed dataset allergens
                              </span>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center justify-between gap-2 pt-1">
                          {!dish.is_available ? (
                            <Badge variant="danger">Unavailable</Badge>
                          ) : (
                            <span className="text-[11px] text-ink-subtle">ID: {dish.id}</span>
                          )}
                          <Button
                            size="sm"
                            disabled={!restaurant.is_open || !dish.is_available || addMutation.isPending}
                            onClick={() => addMutation.mutate(dish.id)}
                          >
                            <Plus className="h-3.5 w-3.5" />
                            Add to cart
                          </Button>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                ))}
              </div>
            )}

            <div className="fixed bottom-4 right-4 z-20 sm:hidden">
              <Button onClick={() => navigate("/genie")} size="lg" className="shadow-card">
                <ShoppingBag className="h-4 w-4" />
                Open cart & Genie
              </Button>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
