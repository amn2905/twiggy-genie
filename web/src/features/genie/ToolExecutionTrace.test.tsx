import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ToolExecutionTrace } from "./ToolExecutionTrace";

describe("ToolExecutionTrace", () => {
  it("is collapsed by default with friendly labels and reveals details on expand", async () => {
    const user = userEvent.setup();
    render(
      <ToolExecutionTrace
        steps={[
          {
            id: "1",
            tool: "search_restaurants",
            status: "success",
            summary: "Found 5 matching restaurants.",
            timestamp: new Date().toISOString(),
          },
          {
            id: "2",
            tool: "place_order",
            status: "blocked",
            error: "Blocked by confirmation gate.",
            timestamp: new Date().toISOString(),
          },
        ]}
      />,
    );

    // Collapsed by default: technical tool names are hidden from casual customers.
    const toggle = screen.getByRole("button", { name: /Details/i });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("search_restaurants")).not.toBeInTheDocument();

    // Expanding reveals technical tool names, summaries, and blocked reason.
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("search_restaurants")).toBeInTheDocument();
    expect(screen.getByText("Found 5 matching restaurants.")).toBeInTheDocument();
    expect(screen.getByText("place_order")).toBeInTheDocument();
    expect(screen.getByText("Blocked by confirmation gate.")).toBeInTheDocument();

    // Clicking again collapses cleanly.
    await user.click(toggle);
    expect(screen.queryByText("search_restaurants")).not.toBeInTheDocument();
  });
});
