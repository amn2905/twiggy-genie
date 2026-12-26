import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { SafeMarkdown, stabilizeStreamingMarkdown } from "./SafeMarkdown";
import { FoodResponseCards, formatAllergenNotice } from "./FoodResponseCards";
import { GenieSpeakingBar, VoiceModeToggle, VoiceRecordingBar } from "./VoiceControls";

describe("SafeMarkdown, FoodResponseCards, and Voice UI components", () => {
  it("renders GFM Markdown tables cleanly and blocks raw HTML/XSS scripts", () => {
    const { container } = render(
      <SafeMarkdown
        content={
          "| Item | Price |\n| --- | --- |\n| Medu Vada | ₹286 |\n\n<script>window.__xss=1</script>\n[Bad](javascript:alert(1))"
        }
      />,
    );
    expect(container.querySelector("table")).toBeTruthy();
    expect(screen.getByText("Medu Vada")).toBeInTheDocument();
    expect(screen.getByText("₹286")).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector('a[href^="javascript:"]')).toBeNull();

    // Streaming stabilizer suppresses incomplete trailing single pipe row
    expect(stabilizeStreamingMarkdown("Intro\n| Item | Price |", true)).toBe("Intro");
  });

  it("renders DishDetailCard with conservative allergen wording and disables unavailable similar dishes", async () => {
    const user = userEvent.setup();
    const onAdd = vi.fn();
    const onSend = vi.fn();

    render(
      <MemoryRouter>
        <FoodResponseCards
          responseType="dish_detail"
          data={{
            restaurant: { id: "R001", name: "Chaat Hub 1", cuisine: "South Indian", is_open: true },
            dish: {
              id: "D0007",
              restaurant_id: "R001",
              restaurant_name: "Chaat Hub 1",
              name: "Medu Vada",
              price_inr: 286,
              veg_type: "veg",
              jain_friendly: true,
              spice_level: 2,
              allergens: [],
              prep_minutes: 20,
              rating: 4.8,
              is_available: true,
            },
            similar_dishes: [
              {
                id: "D0008",
                name: "Sold Out Dosa",
                price_inr: 199,
                veg_type: "veg",
                jain_friendly: false,
                spice_level: 3,
                allergens: null,
                is_available: false,
              },
            ],
          }}
          busyDishId={null}
          disabled={false}
          onAddToCart={onAdd}
          onUpdateCartQty={vi.fn()}
          onRemoveCartItem={vi.fn()}
          onPreviewOrder={vi.fn()}
          onSendMessage={onSend}
        />
      </MemoryRouter>,
    );

    expect(screen.getByText("Medu Vada")).toBeInTheDocument();
    expect(screen.getByText("₹286")).toBeInTheDocument();
    expect(screen.getByText("2/5 — Mild")).toBeInTheDocument();
    expect(screen.getByText("No allergens listed by the restaurant.")).toBeInTheDocument();
    expect(screen.getByText("Allergen information unavailable.")).toBeInTheDocument();
    expect(document.body.textContent?.toLowerCase()).not.toContain("allergen-free");

    // Unavailable dish cannot be added
    const disabledBtns = screen.getAllByRole("button", { name: /Unavailable/i });
    expect(disabledBtns[0]).toBeDisabled();

    await user.click(screen.getByRole("button", { name: /Add to Cart/i }));
    expect(onAdd).toHaveBeenCalledTimes(1);

    expect(formatAllergenNotice(null).text).toBe("Allergen information unavailable.");
    expect(formatAllergenNotice([]).text).toBe("No allergens listed by the restaurant.");
    expect(formatAllergenNotice(["peanuts"]).text).toBe("Contains: peanuts.");
  });

  it("supports VoiceModeToggle, transcript edit comparison, and GenieSpeakingBar interruption", async () => {
    const user = userEvent.setup();
    const onMode = vi.fn();
    const onPause = vi.fn();
    const onStop = vi.fn();
    const onInterrupt = vi.fn();

    render(
      <div>
        <VoiceModeToggle mode="text" onChange={onMode} />
        <VoiceRecordingBar
          captureState="TRANSCRIPT_READY"
          languageLabel="Hinglish"
          interimText=""
          error={null}
          lowConfidence={false}
          unfinalized={false}
          originalTranscript="ek massala dosa"
          editedText="ek masala dosa"
          onStop={vi.fn()}
          onCancel={vi.fn()}
          onRetry={vi.fn()}
        />
        <GenieSpeakingBar
          speechState="speaking"
          voiceWarning={null}
          speechError={null}
          onPause={onPause}
          onResume={vi.fn()}
          onStop={onStop}
          onReplay={vi.fn()}
          onInterruptSpeak={onInterrupt}
        />
      </div>,
    );

    await user.click(screen.getByRole("button", { name: /Voice/i }));
    expect(onMode).toHaveBeenCalledWith("voice");
    expect(screen.getByText(/Heard originally:/i)).toBeInTheDocument();
    expect(screen.getByText(/Genie is speaking/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Pause$/i }));
    expect(onPause).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: /^Stop$/i }));
    expect(onStop).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: /^Speak$/i }));
    expect(onInterrupt).toHaveBeenCalledTimes(1);
  });
});
