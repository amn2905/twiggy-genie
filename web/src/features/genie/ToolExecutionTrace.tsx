import { useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Loader2,
  ShieldBan,
  Wrench,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { LiveToolStep } from "@/stores/genieStore";
import { cn } from "@/lib/utils";

const FRIENDLY_LABELS: Record<string, string> = {
  search_restaurants: "Searching restaurants",
  get_menu: "Checking the menu",
  add_to_cart: "Adding to your cart",
  view_cart: "Checking your cart",
  preview_order: "Preparing order preview",
  place_order: "Confirming order placement",
  track_order: "Checking order status",
  cancel_order: "Cancelling order",
  approve_budget_override: "Recording budget approval",
  approve_high_value: "Recording high-value approval",
  update_cart_item: "Updating quantity",
  remove_cart_item: "Removing item",
  clear_cart: "Clearing cart",
};

function friendlyStepLabel(tool: string): string {
  return FRIENDLY_LABELS[tool] || "Checking availability";
}

function StatusIcon({ status }: { status: LiveToolStep["status"] }) {
  switch (status) {
    case "running":
      return <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-500" />;
    case "success":
      return <CheckCircle2 className="h-3.5 w-3.5 text-success" />;
    case "blocked":
      return <ShieldBan className="h-3.5 w-3.5 text-warning" />;
    case "failed":
      return <XCircle className="h-3.5 w-3.5 text-danger" />;
    default:
      return <Clock className="h-3.5 w-3.5 text-ink-subtle" />;
  }
}

function statusBadgeVariant(status: LiveToolStep["status"]) {
  if (status === "success") return "success" as const;
  if (status === "failed") return "danger" as const;
  if (status === "blocked") return "warning" as const;
  if (status === "running") return "default" as const;
  return "neutral" as const;
}

export function ToolExecutionTrace({ steps }: { steps: LiveToolStep[] }) {
  // Collapsed by default so customer-facing answers stay front and center.
  const [expanded, setExpanded] = useState(false);
  if (steps.length === 0) return null;

  const runningStep = steps.find((s) => s.status === "running");
  const latestStep = runningStep || steps[steps.length - 1];
  const headerStatus = runningStep
    ? `${friendlyStepLabel(runningStep.tool)}...`
    : `${friendlyStepLabel(latestStep.tool)} · ${steps.length} check${steps.length === 1 ? "" : "s"}`;

  return (
    <div className="rounded-xl border border-line/80 bg-surface/80 overflow-hidden">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between gap-2 px-3.5 py-2 text-left hover:bg-cream/60 transition-colors"
      >
        <div className="flex min-w-0 items-center gap-2">
          {runningStep ? (
            <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-brand-500" />
          ) : (
            <Wrench className="h-3.5 w-3.5 shrink-0 text-ink-subtle" />
          )}
          <span className="truncate text-xs font-medium text-ink-muted">{headerStatus}</span>
        </div>
        <div className="flex shrink-0 items-center gap-1.5 text-[11px] text-ink-subtle">
          <span>{expanded ? "Hide details" : "Details"}</span>
          {expanded ? (
            <ChevronUp className="h-3.5 w-3.5" />
          ) : (
            <ChevronDown className="h-3.5 w-3.5" />
          )}
        </div>
      </button>

      {expanded ? (
        <ul
          className="divide-y divide-line border-t border-line px-3.5 py-1"
          aria-label="Activity details"
        >
          {steps.map((step) => (
            <li key={step.id} className="flex items-start justify-between gap-3 py-2 text-xs">
              <div className="flex items-start gap-2 min-w-0">
                <span className="mt-0.5 shrink-0">
                  <StatusIcon status={step.status} />
                </span>
                <div className="min-w-0">
                  <p className="font-medium text-ink">
                    {friendlyStepLabel(step.tool)}{" "}
                    <code className="ml-1 rounded bg-cream px-1 py-0.5 font-mono text-[10px] font-normal text-ink-muted">
                      {step.tool}
                    </code>
                  </p>
                  {step.summary ? (
                    <p className="mt-0.5 text-ink-muted">{step.summary}</p>
                  ) : null}
                  {step.error ? (
                    <p className={cn("mt-0.5", step.status === "blocked" ? "text-amber-800" : "text-danger")}>
                      {step.error}
                    </p>
                  ) : null}
                </div>
              </div>
              <Badge variant={statusBadgeVariant(step.status)} className="shrink-0 capitalize">
                {step.status === "success" ? "Done" : step.status}
              </Badge>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
