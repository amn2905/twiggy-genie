import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Clock, Cloud, CloudRain, RefreshCw, Sun, Thermometer } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuthStore } from "@/stores/authStore";
import { suggestionsApi } from "@/lib/api/suggestions";
import { formatInr } from "@/lib/utils";

function WeatherIcon({ condition }: { condition: string }) {
  if (condition === "rain") return <CloudRain className="h-3.5 w-3.5 text-blue-600" />;
  if (condition === "hot") return <Sun className="h-3.5 w-3.5 text-amber-500" />;
  if (condition === "cold") return <Thermometer className="h-3.5 w-3.5 text-sky-600" />;
  return <Cloud className="h-3.5 w-3.5 text-ink-muted" />;
}

export function ContextualSuggestionsPanel({
  onAskGenie,
}: {
  onAskGenie: (prompt: string) => void;
}) {
  const user = useAuthStore((s) => s.user);
  const query = useQuery({
    queryKey: ["genie-suggestions"],
    queryFn: () => suggestionsApi.get(4),
    enabled: Boolean(user),
    staleTime: 5 * 60_000,
    retry: 0,
  });

  if (query.isLoading) {
    return (
      <div className="rounded-2xl border border-line bg-surface p-4 text-xs text-ink-muted">
        Loading local meal &amp; weather suggestions...
      </div>
    );
  }
  if (query.isError || !query.data) return null;

  const data = query.data;
  if (data.dishes.length === 0) return null;

  return (
    <section
      aria-label="Contextual suggestions"
      className="rounded-2xl border border-line bg-surface p-4 shadow-sm space-y-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge variant="neutral">
            <Clock className="h-3 w-3" />
            {data.meal_label}
          </Badge>
          {data.weather.available ? (
            <Badge variant={data.weather.is_stale ? "warning" : "neutral"}>
              <WeatherIcon condition={data.weather.condition} />
              {data.weather.condition}
              {data.weather.temperature_c !== null ? ` · ${Math.round(data.weather.temperature_c)}°C` : ""}
              {data.weather.is_stale ? " (cached)" : ""}
            </Badge>
          ) : null}
          {data.city ? <span className="text-ink-muted">{data.city}</span> : null}
        </div>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="h-7 px-2 text-xs"
          onClick={() => query.refetch()}
          disabled={query.isFetching}
        >
          <RefreshCw className={query.isFetching ? "h-3 w-3 animate-spin" : "h-3 w-3"} />
          Refresh
        </Button>
      </div>

      <div className="grid gap-2 sm:grid-cols-2">
        {data.dishes.map((dish) => (
          <div
            key={dish.dish_id}
            className="flex flex-col justify-between rounded-xl border border-line bg-cream/40 p-3"
          >
            <div>
              <div className="flex items-start justify-between gap-2">
                <p className="text-xs font-semibold text-ink">{dish.dish_name}</p>
                <span className="shrink-0 text-xs font-bold text-ink">
                  {formatInr(dish.price_inr)}
                </span>
              </div>
              <p className="mt-0.5 text-[11px] text-ink-muted">
                <Link
                  to={`/restaurants/${dish.restaurant_id}`}
                  className="hover:text-brand-600 hover:underline"
                >
                  {dish.restaurant_name}
                </Link>{" "}
                · ~{dish.eta_minutes}m
              </p>
              <p className="mt-1 text-[11px] text-ink-subtle">{dish.reason}</p>
            </div>
            <div className="mt-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="h-7 px-2.5 text-[11px]"
                onClick={() =>
                  onAskGenie(
                    `Tell me more about ${dish.dish_name} (${dish.dish_id}) from ${dish.restaurant_name} (${dish.restaurant_id}).`,
                  )
                }
              >
                Ask Genie
              </Button>
            </div>
          </div>
        ))}
      </div>

      {data.weather.available && data.weather.attribution ? (
        <p className="text-[10px] text-ink-subtle">
          <a
            href="https://open-meteo.com/"
            target="_blank"
            rel="noreferrer"
            className="underline hover:text-ink"
          >
            {data.weather.attribution}
          </a>
          {data.weather.observed_at ? ` · observed ${data.weather.observed_at}` : ""}
        </p>
      ) : null}
    </section>
  );
}
