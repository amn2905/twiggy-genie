import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  MapPin,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { ActiveApprovalPrompt } from "@/stores/genieStore";
import type { PreviewSummaryPayload } from "@/types/api";
import { formatInr } from "@/lib/utils";

export function OrderPreviewCard({
  preview,
  conversationState,
  approvalPrompt,
  cartStaleNotice,
  disabled,
  onApproveBudget,
  onApproveHighValue,
  onConfirmOrder,
  onCancel,
  onEditCart,
  onRefreshPreview,
}: {
  preview: PreviewSummaryPayload;
  conversationState: string;
  approvalPrompt: ActiveApprovalPrompt | null;
  cartStaleNotice: boolean;
  disabled: boolean;
  onApproveBudget: () => void;
  onApproveHighValue: () => void;
  onConfirmOrder: () => void;
  onCancel: () => void;
  onEditCart: () => void;
  onRefreshPreview: () => void;
}) {
  const needsBudget =
    conversationState === "AWAITING_BUDGET_APPROVAL" ||
    approvalPrompt?.type === "budget_override";
  const needsHighValue =
    conversationState === "AWAITING_HIGH_VALUE_APPROVAL" ||
    approvalPrompt?.type === "high_value";
  const readyToConfirm =
    !cartStaleNotice &&
    !needsBudget &&
    !needsHighValue &&
    conversationState === "AWAITING_ORDER_CONFIRMATION";

  const bothRequired = Boolean(
    preview.requires_budget_override && preview.requires_high_value_confirm,
  );

  return (
    <section
      aria-label="Order preview and confirmation"
      className="rounded-2xl border-2 border-brand-200 bg-surface p-5 shadow-card space-y-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-base font-bold text-ink">Order preview</h3>
            {preview.confirmation_reference ? (
              <Badge variant="neutral">Ref {preview.confirmation_reference}</Badge>
            ) : null}
          </div>
          <p className="mt-0.5 text-sm text-ink-muted">
            {preview.restaurant_name || "Restaurant"}
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <Badge variant={preview.dietary_validation?.passed === false ? "danger" : "success"}>
            <ShieldCheck className="h-3 w-3" />
            Diet verified
          </Badge>
          <Badge variant={preview.allergen_validation?.passed === false ? "danger" : "success"}>
            <ShieldCheck className="h-3 w-3" />
            Allergens verified
          </Badge>
        </div>
      </div>

      {cartStaleNotice ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900"
        >
          <div className="flex items-start gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-warning mt-0.5" />
            <span>
              Your cart changed after this preview was generated. Request a fresh preview before approving or placing the order.
            </span>
          </div>
          <Button size="sm" variant="secondary" onClick={onRefreshPreview} disabled={disabled}>
            Refresh preview
          </Button>
        </div>
      ) : null}

      <ul className="divide-y divide-line rounded-xl border border-line bg-cream/40 px-3.5 py-1">
        {(preview.items ?? []).map((item, idx) => (
          <li key={`${item.dish_id ?? item.dish_name}-${idx}`} className="flex justify-between gap-3 py-2 text-sm">
            <span className="text-ink">
              <strong>{item.quantity ?? 1}×</strong> {item.dish_name}
            </span>
            <span className="font-medium text-ink">
              {formatInr(item.line_total_inr)}
            </span>
          </li>
        ))}
      </ul>

      <div className="grid gap-2 text-xs sm:grid-cols-2">
        <div className="flex items-center gap-1.5 text-ink-muted">
          <Clock className="h-3.5 w-3.5 text-brand-500" />
          ETA: ~{preview.eta_minutes ?? "—"} min
        </div>
        {preview.delivery_address ? (
          <div className="flex items-center gap-1.5 text-ink-muted">
            <MapPin className="h-3.5 w-3.5 text-brand-500 shrink-0" />
            <span className="truncate">{preview.delivery_address}</span>
          </div>
        ) : null}
      </div>

      <div className="space-y-1 border-t border-line pt-3 text-xs">
        <div className="flex justify-between text-ink-muted">
          <span>Subtotal</span>
          <span>{formatInr(preview.subtotal_inr)}</span>
        </div>
        <div className="flex justify-between text-ink-muted">
          <span>Delivery fee</span>
          <span>{formatInr(preview.delivery_fee_inr)}</span>
        </div>
        <div className="flex justify-between text-ink-muted">
          <span>Service fee</span>
          <span>{formatInr(preview.service_fee_inr)}</span>
        </div>
        <div className="flex justify-between pt-1.5 text-base font-bold text-ink">
          <span>Final payable amount</span>
          <span>{formatInr(preview.final_total_inr)}</span>
        </div>
      </div>

      {/* Independent Approval Requirements */}
      {bothRequired ? (
        <div className="space-y-2">
          <div className="flex items-center justify-between rounded-xl border border-line bg-cream/60 px-3 py-2 text-xs">
            <span className="font-medium text-ink">1. One-time budget override approval</span>
            <Badge variant={needsBudget ? "warning" : "success"}>
              {needsBudget ? "Required" : "Approved"}
            </Badge>
          </div>
          <div className="flex items-center justify-between rounded-xl border border-line bg-cream/60 px-3 py-2 text-xs">
            <span className="font-medium text-ink">2. High-value order (&gt; ₹2,000) confirmation</span>
            <Badge variant={needsBudget ? "neutral" : needsHighValue ? "warning" : "success"}>
              {needsBudget ? "Pending step 1" : needsHighValue ? "Required" : "Approved"}
            </Badge>
          </div>
        </div>
      ) : null}

      {!cartStaleNotice && needsBudget ? (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 space-y-3">
          <div className="flex items-start gap-2 text-sm text-amber-950">
            <AlertTriangle className="h-5 w-5 shrink-0 text-warning mt-0.5" />
            <div>
              <p className="font-semibold">Your order exceeds your default budget.</p>
              <p className="mt-0.5 text-xs text-amber-900">
                Saved budget: {formatInr(preview.saved_default_budget_inr)} · Difference:{" "}
                <strong>{formatInr(preview.budget_excess_inr)}</strong>. Approving applies once and does not change your saved budget.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button onClick={onApproveBudget} disabled={disabled}>
              Approve budget override
            </Button>
            <Button variant="outline" onClick={onEditCart} disabled={disabled}>
              Go back and edit cart
            </Button>
            <Button variant="ghost" onClick={onCancel} disabled={disabled}>
              Cancel
            </Button>
          </div>
        </div>
      ) : null}

      {!cartStaleNotice && !needsBudget && needsHighValue ? (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 space-y-3">
          <div className="flex items-start gap-2 text-sm text-amber-950">
            <AlertTriangle className="h-5 w-5 shrink-0 text-warning mt-0.5" />
            <div>
              <p className="font-semibold">This order requires additional high-value confirmation.</p>
              <p className="mt-0.5 text-xs text-amber-900">
                Final payable amount: <strong>{formatInr(preview.final_total_inr)}</strong> (threshold{" "}
                {formatInr(preview.high_value_threshold_inr ?? 2000)}).
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button onClick={onApproveHighValue} disabled={disabled}>
              Approve high-value order
            </Button>
            <Button variant="outline" onClick={onEditCart} disabled={disabled}>
              Go back and edit cart
            </Button>
            <Button variant="ghost" onClick={onCancel} disabled={disabled}>
              Cancel
            </Button>
          </div>
        </div>
      ) : null}

      {readyToConfirm ? (
        <div className="rounded-xl border border-green-200 bg-green-50/70 p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-ink">
            <CheckCircle2 className="h-5 w-5 text-success" />
            Ready to place your order?
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="success" onClick={onConfirmOrder} disabled={disabled}>
              Confirm and place order
            </Button>
            <Button variant="outline" onClick={onEditCart} disabled={disabled}>
              Go back and edit cart
            </Button>
            <Button variant="ghost" onClick={onCancel} disabled={disabled}>
              <XCircle className="h-4 w-4" />
              Cancel
            </Button>
          </div>
        </div>
      ) : null}
    </section>
  );
}
