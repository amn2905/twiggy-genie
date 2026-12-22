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
  const [expanded, setExpanded] = useState(true);
  if (steps.length === 0) return null;

  const runningCount = steps.filter((s) => s.status === "running").length;

  return (
    <div className="rounded-2xl border border-line bg-surface shadow-soft overflow-hidden">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between px-4 py-2.5 text-left hover:bg-cream/60 transition-colors"
      >
        <div className="flex items-center gap-2">
          <Wrench className="h-4 w-4 text-brand-600" />
          <span className="text-xs font-semibold text-ink">Tool execution trace</span>
          <Badge variant={runningCount > 0 ? "default" : "neutral"}>
            {runningCount > 0 ? `${runningCount} running` : `${steps.length} step${steps.length === 1 ? "" : "s"}`}
          </Badge>
        </div>
        {expanded ? (
          <ChevronUp className="h-4 w-4 text-ink-muted" />
        ) : (
          <ChevronDown className="h-4 w-4 text-ink-muted" />
        )}
      </button>

      {expanded ? (
        <ul className="divide-y divide-line border-t border-line px-4 py-1" aria-label="Tool execution events">
          {steps.map((step) => (
            <li key={step.id} className="flex items-start justify-between gap-3 py-2.5 text-xs">
              <div className="flex items-start gap-2.5 min-w-0">
                <span className="mt-0.5 shrink-0">
                  <StatusIcon status={step.status} />
                </span>
                <div className="min-w-0">
                  <code className="rounded bg-cream px-1.5 py-0.5 font-mono text-[11px] font-semibold text-ink">
                    {step.tool}
                  </code>
                  {step.summary ? (
                    <p className="mt-1 text-ink-muted">{step.summary}</p>
                  ) : null}
                  {step.error ? (
                    <p className={cn("mt-1", step.status === "blocked" ? "text-amber-800" : "text-danger")}>
                      {step.error}
                    </p>
                  ) : null}
                </div>
              </div>
              <Badge variant={statusBadgeVariant(step.status)} className="shrink-0 capitalize">
                {step.status === "success" ? "Completed" : step.status}
              </Badge>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
