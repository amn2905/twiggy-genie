import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ToolExecutionTrace } from "./ToolExecutionTrace";

describe("ToolExecutionTrace", () => {
  it("renders tool statuses and toggles expand/collapse", async () => {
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

    expect(screen.getByText("search_restaurants")).toBeInTheDocument();
    expect(screen.getByText("Found 5 matching restaurants.")).toBeInTheDocument();
    expect(screen.getByText("place_order")).toBeInTheDocument();
    expect(screen.getByText("Blocked by confirmation gate.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Tool execution trace/i }));
    expect(screen.queryByText("search_restaurants")).not.toBeInTheDocument();
  });
});
