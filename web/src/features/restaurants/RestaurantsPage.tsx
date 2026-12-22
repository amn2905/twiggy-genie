import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ChevronLeft,
  ChevronRight,
  Clock,
  MapPin,
  RotateCcw,
  Search,
  Star,
  Store,
} from "lucide-react";
import { AppHeader } from "@/components/layout/AppHeader";
import { EmptyState, ErrorState } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { restaurantsApi } from "@/lib/api/restaurants";
import {
  KNOWN_CITIES,
  KNOWN_CUISINES,
  formatRating,
  priceBandLabel,
} from "@/lib/utils";
import type { RestaurantFilters } from "@/types/api";

const INITIAL_FILTERS: RestaurantFilters = {
  city: "",
  cuisine: "",
  search: "",
  is_open: true,
  min_rating: undefined,
  veg_available: undefined,
  jain_available: undefined,
  price_band: undefined,
  max_eta_minutes: undefined,
  page: 1,
  page_size: 12,
};

export function RestaurantsPage() {
  const [searchDraft, setSearchDraft] = useState("");
  const [filters, setFilters] = useState<RestaurantFilters>(INITIAL_FILTERS);

  const query = useQuery({
    queryKey: ["restaurants", filters],
    queryFn: () => restaurantsApi.list(filters),
  });

  function updateFilter<K extends keyof RestaurantFilters>(key: K, value: RestaurantFilters[K]) {
    setFilters((prev) => ({ ...prev, [key]: value, page: 1 }));
  }

  function resetFilters() {
    setSearchDraft("");
    setFilters(INITIAL_FILTERS);
  }

  const items = query.data?.items ?? [];
  const pagination = query.data?.pagination;

  return (
    <div className="min-h-screen bg-cream">
      <AppHeader />
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">
              Explore restaurants
            </h1>
            <p className="mt-1 text-sm text-ink-muted">
              Live inventory with server-side dietary, ETA, rating, and availability filters.
            </p>
          </div>
          <Button variant="ghost" size="sm" onClick={resetFilters}>
            <RotateCcw className="h-4 w-4" />
            Reset filters
          </Button>
        </div>

        {/* Server-side filter panel */}
        <Card className="border-line p-4 space-y-4">
          <form
            className="flex flex-wrap gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              updateFilter("search", searchDraft.trim() || undefined);
            }}
          >
            <div className="relative flex-1 min-w-[220px]">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-subtle" />
              <Input
                value={searchDraft}
                onChange={(e) => setSearchDraft(e.target.value)}
                placeholder="Search restaurants by name or keyword..."
                aria-label="Search restaurants"
                className="pl-9"
              />
            </div>
            <Button type="submit">Search</Button>
          </form>

          <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-6">
            <select
              aria-label="Filter by city"
              value={filters.city || ""}
              onChange={(e) => updateFilter("city", e.target.value || undefined)}
              className="h-10 rounded-xl border border-line bg-surface px-3 text-sm text-ink"
            >
              <option value="">All cities</option>
              {KNOWN_CITIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by cuisine"
              value={filters.cuisine || ""}
              onChange={(e) => updateFilter("cuisine", e.target.value || undefined)}
              className="h-10 rounded-xl border border-line bg-surface px-3 text-sm text-ink"
            >
              <option value="">All cuisines</option>
              {KNOWN_CUISINES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by minimum rating"
              value={filters.min_rating ?? ""}
              onChange={(e) =>
                updateFilter("min_rating", e.target.value ? Number(e.target.value) : undefined)
              }
              className="h-10 rounded-xl border border-line bg-surface px-3 text-sm text-ink"
            >
              <option value="">Any rating</option>
              <option value="3.5">3.5+ stars</option>
              <option value="4">4.0+ stars</option>
              <option value="4.5">4.5+ stars</option>
            </select>

            <select
              aria-label="Filter by price range"
              value={filters.price_band ?? ""}
              onChange={(e) =>
                updateFilter("price_band", e.target.value ? Number(e.target.value) : undefined)
              }
              className="h-10 rounded-xl border border-line bg-surface px-3 text-sm text-ink"
            >
              <option value="">Any price</option>
              <option value="1">₹ Budget</option>
              <option value="2">₹₹ Moderate</option>
              <option value="3">₹₹₹ Premium</option>
            </select>

            <select
              aria-label="Filter by maximum delivery ETA"
              value={filters.max_eta_minutes ?? ""}
              onChange={(e) =>
                updateFilter("max_eta_minutes", e.target.value ? Number(e.target.value) : undefined)
              }
              className="h-10 rounded-xl border border-line bg-surface px-3 text-sm text-ink"
            >
              <option value="">Any ETA</option>
              <option value="25">≤ 25 min</option>
              <option value="35">≤ 35 min</option>
              <option value="45">≤ 45 min</option>
            </select>

            <select
              aria-label="Filter by open status"
              value={filters.is_open === undefined ? "all" : filters.is_open ? "open" : "closed"}
              onChange={(e) =>
                updateFilter(
                  "is_open",
                  e.target.value === "all" ? undefined : e.target.value === "open",
                )
              }
              className="h-10 rounded-xl border border-line bg-surface px-3 text-sm text-ink"
            >
              <option value="open">Open now</option>
              <option value="all">All statuses</option>
              <option value="closed">Closed</option>
            </select>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => updateFilter("veg_available", filters.veg_available ? undefined : true)}
              className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                filters.veg_available
                  ? "border-success bg-green-50 text-green-700"
                  : "border-line bg-surface text-ink-muted hover:border-brand-200"
              }`}
            >
              Vegetarian options
            </button>
            <button
              type="button"
              onClick={() => updateFilter("jain_available", filters.jain_available ? undefined : true)}
              className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                filters.jain_available
                  ? "border-brand-500 bg-brand-50 text-brand-700"
                  : "border-line bg-surface text-ink-muted hover:border-brand-200"
              }`}
            >
              Jain-friendly options
            </button>
          </div>
        </Card>

        {query.isLoading ? (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-48 w-full rounded-2xl" />
            ))}
          </div>
        ) : query.isError ? (
          <ErrorState
            message={query.error instanceof Error ? query.error.message : "Failed to load restaurants."}
            onRetry={() => query.refetch()}
          />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<Store className="h-6 w-6" />}
            title="No restaurants match those filters"
            description="Try widening your delivery ETA, price range, or cuisine filter."
            action={
              <Button variant="outline" onClick={resetFilters}>
                Reset filters
              </Button>
            }
          />
        ) : (
          <>
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {items.map((r) => (
                <Link key={r.id} to={`/restaurants/${r.id}`} className="group block">
                  <Card className="h-full border-line transition-all duration-150 group-hover:border-brand-300 group-hover:shadow-card">
                    <CardContent className="p-5 space-y-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <h2 className="truncate text-base font-bold text-ink group-hover:text-brand-600 transition-colors">
                            {r.name}
                          </h2>
                          <p className="mt-0.5 text-xs text-ink-muted">{r.cuisine}</p>
                        </div>
                        <Badge variant={r.is_open ? "success" : "danger"}>
                          {r.is_open ? "Open" : "Closed"}
                        </Badge>
                      </div>

                      <div className="flex flex-wrap items-center gap-3 text-xs text-ink-muted">
                        <span className="inline-flex items-center gap-1 font-semibold text-ink">
                          <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                          {formatRating(r.rating)}
                        </span>
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="h-3.5 w-3.5 text-brand-500" />
                          {r.city}
                        </span>
                        <span>{priceBandLabel(r.price_band)}</span>
                        {r.estimated_eta_minutes ? (
                          <span className="inline-flex items-center gap-1">
                            <Clock className="h-3.5 w-3.5 text-brand-500" />
                            ~{r.estimated_eta_minutes} min
                          </span>
                        ) : null}
                      </div>

                      <div className="flex items-center justify-between border-t border-line pt-3 text-xs">
                        <span className="text-ink-subtle">Hours: {r.open_hours}</span>
                        <span className="font-semibold text-brand-600">
                          {r.is_open ? "View menu →" : "Browse menu (closed)"}
                        </span>
                      </div>
                    </CardContent>
                  </Card>
                </Link>
              ))}
            </div>

            {pagination && pagination.total_pages > 1 ? (
              <div className="flex items-center justify-between border-t border-line pt-4">
                <p className="text-xs text-ink-muted">
                  Page {pagination.page} of {pagination.total_pages} ({pagination.total_items} restaurants)
                </p>
                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={pagination.page <= 1}
                    onClick={() => setFilters((p) => ({ ...p, page: (p.page ?? 1) - 1 }))}
                  >
                    <ChevronLeft className="h-4 w-4" />
                    Previous
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={pagination.page >= pagination.total_pages}
                    onClick={() => setFilters((p) => ({ ...p, page: (p.page ?? 1) + 1 }))}
                  >
                    Next
                    <ChevronRight className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            ) : null}
          </>
        )}
      </main>
    </div>
  );
}
