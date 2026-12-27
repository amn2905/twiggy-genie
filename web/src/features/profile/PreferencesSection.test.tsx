import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PreferencesSection } from "./PreferencesSection";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const mockList = vi.fn();
const mockCreate = vi.fn();
const mockRemove = vi.fn();
const mockClear = vi.fn();
const mockSync = vi.fn();
const mockUpdateSettings = vi.fn();

vi.mock("@/lib/api/preferences", () => ({
  preferencesApi: {
    list: (...args: unknown[]) => mockList(...args),
    create: (...args: unknown[]) => mockCreate(...args),
    update: vi.fn(),
    remove: (...args: unknown[]) => mockRemove(...args),
    clear: (...args: unknown[]) => mockClear(...args),
    sync: (...args: unknown[]) => mockSync(...args),
    updateSettings: (...args: unknown[]) => mockUpdateSettings(...args),
  },
}));

function renderSection() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <PreferencesSection />
    </QueryClientProvider>,
  );
}

describe("PreferencesSection", () => {
  it("renders source badges, safety notice, explicit creation, and deletion", async () => {
    mockList.mockResolvedValue({
      learning_enabled: true,
      total: 2,
      note: "soft guidance",
      preferences: [
        {
          id: "p1",
          category: "preferred_cuisine",
          value: { cuisine: "South Indian" },
          source: "explicit",
          confidence: 1.0,
          evidence_count: 1,
          evidence_summary: "Explicitly saved by user.",
          is_active: true,
          expires_at: null,
          created_at: "2026-12-27T00:00:00Z",
          updated_at: "2026-12-27T00:00:00Z",
        },
        {
          id: "p2",
          category: "frequent_dish",
          value: { name: "Masala Dosa" },
          source: "order_history",
          confidence: 0.72,
          evidence_count: 3,
          evidence_summary: "Ordered Masala Dosa in 3 completed orders.",
          is_active: true,
          expires_at: "2027-03-27T00:00:00Z",
          created_at: "2026-12-27T00:00:00Z",
          updated_at: "2026-12-27T00:00:00Z",
        },
      ],
    });
    mockCreate.mockResolvedValue({ id: "p3" });
    mockRemove.mockResolvedValue(undefined);

    renderSection();
    expect(await screen.findByText("South Indian")).toBeInTheDocument();
    expect(screen.getByText("Explicit")).toBeInTheDocument();
    expect(screen.getByText("Order history")).toBeInTheDocument();
    expect(screen.getByText(/always override saved preferences/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/preference value/i), { target: { value: "Biryani" } });
    fireEvent.click(screen.getByRole("button", { name: /^Save$/i }));
    await waitFor(() =>
      expect(mockCreate).toHaveBeenCalledWith({
        category: "preferred_cuisine",
        value: { cuisine: "Biryani" },
      }),
    );

    fireEvent.click(screen.getByLabelText("Delete Preferred cuisine"));
    await waitFor(() => expect(mockRemove).toHaveBeenCalledWith("p1"));
  });
});
