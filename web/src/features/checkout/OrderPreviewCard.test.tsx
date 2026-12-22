import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OrderPreviewCard } from "./OrderPreviewCard";
import type { PreviewSummaryPayload } from "@/types/api";

const BASE_PREVIEW: PreviewSummaryPayload = {
  restaurant_name: "Chaat Hub 1",
  items: [{ dish_id: "D0001", dish_name: "Mysore Masala Dosa", quantity: 7, line_total_inr: 2401 }],
  subtotal_inr: 2401,
  delivery_fee_inr: 35,
  service_fee_inr: 0,
  final_total_inr: 2436,
  eta_minutes: 32,
  delivery_address: "10 MG Road, Bengaluru",
  dietary_validation: { passed: true, status: "PASS", details: "OK" },
  allergen_validation: { passed: true, status: "PASS", details: "OK" },
  saved_default_budget_inr: 400,
  budget_excess_inr: 2036,
  requires_budget_override: true,
  requires_high_value_confirm: true,
  high_value_threshold_inr: 2000,
  confirmation_reference: "ref_abc123",
};

describe("OrderPreviewCard", () => {
  it("shows both requirements separately and hides final confirm during budget gate", async () => {
    const user = userEvent.setup();
    const onApproveBudget = vi.fn();
    render(
      <OrderPreviewCard
        preview={BASE_PREVIEW}
        conversationState="AWAITING_BUDGET_APPROVAL"
        approvalPrompt={{
          type: "budget_override",
          confirmationReference: "ref_abc123",
          savedDefaultBudgetInr: 400,
          budgetExcessInr: 2036,
          finalTotalInr: 2436,
        }}
        cartStaleNotice={false}
        disabled={false}
        onApproveBudget={onApproveBudget}
        onApproveHighValue={vi.fn()}
        onConfirmOrder={vi.fn()}
        onCancel={vi.fn()}
        onEditCart={vi.fn()}
        onRefreshPreview={vi.fn()}
      />,
    );

    expect(screen.getByText(/Your order exceeds your default budget/i)).toBeInTheDocument();
    expect(screen.getByText(/High-value order/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Confirm and place order/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Approve budget override/i }));
    expect(onApproveBudget).toHaveBeenCalledTimes(1);
  });

  it("shows independent high-value approval button after budget step", async () => {
    const user = userEvent.setup();
    const onApproveHighValue = vi.fn();
    render(
      <OrderPreviewCard
        preview={BASE_PREVIEW}
        conversationState="AWAITING_HIGH_VALUE_APPROVAL"
        approvalPrompt={{
          type: "high_value",
          confirmationReference: "ref_abc123",
          finalTotalInr: 2436,
          thresholdInr: 2000,
        }}
        cartStaleNotice={false}
        disabled={false}
        onApproveBudget={vi.fn()}
        onApproveHighValue={onApproveHighValue}
        onConfirmOrder={vi.fn()}
        onCancel={vi.fn()}
        onEditCart={vi.fn()}
        onRefreshPreview={vi.fn()}
      />,
    );

    expect(screen.getByText(/additional high-value confirmation/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Confirm and place order/i })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Approve high-value order/i }));
    expect(onApproveHighValue).toHaveBeenCalledTimes(1);
  });

  it("shows Confirm and place order only in AWAITING_ORDER_CONFIRMATION without stale notice", async () => {
    const user = userEvent.setup();
    const onConfirmOrder = vi.fn();
    const { rerender } = render(
      <OrderPreviewCard
        preview={BASE_PREVIEW}
        conversationState="AWAITING_ORDER_CONFIRMATION"
        approvalPrompt={{
          type: "final_confirmation",
          confirmationReference: "ref_abc123",
          finalTotalInr: 2436,
        }}
        cartStaleNotice={false}
        disabled={false}
        onApproveBudget={vi.fn()}
        onApproveHighValue={vi.fn()}
        onConfirmOrder={onConfirmOrder}
        onCancel={vi.fn()}
        onEditCart={vi.fn()}
        onRefreshPreview={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: /Confirm and place order/i }));
    expect(onConfirmOrder).toHaveBeenCalledTimes(1);

    rerender(
      <OrderPreviewCard
        preview={BASE_PREVIEW}
        conversationState="AWAITING_ORDER_CONFIRMATION"
        approvalPrompt={null}
        cartStaleNotice={true}
        disabled={false}
        onApproveBudget={vi.fn()}
        onApproveHighValue={vi.fn()}
        onConfirmOrder={onConfirmOrder}
        onCancel={vi.fn()}
        onEditCart={vi.fn()}
        onRefreshPreview={vi.fn()}
      />,
    );
    expect(screen.queryByRole("button", { name: /Confirm and place order/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Refresh preview/i })).toBeInTheDocument();
  });
});
