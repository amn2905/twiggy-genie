import { describe, expect, it } from "vitest";
import { extractInviteTokenFromHash } from "@/lib/api/groups";
import { normalizeVoiceTranscript, speechRecognitionLangTag } from "@/lib/voice/normalize";
import { createSttAdapter } from "@/lib/voice/stt";
import { sanitizeTextForSpeech } from "@/lib/voice/tts";

describe("voice normalization, TTS sanitization, STT fallback, and invite hash extraction", () => {
  it("preserves negation, quantities, allergens, and normalizes spoken rupees safely", () => {
    const res = normalizeVoiceTranscript(
      "um um yaar no peanuts please, two dosas under rupees 300",
      0.92,
    );
    expect(res.text).toBe("yaar no peanuts please, two dosas under ₹300");
    expect(res.text).toContain("no peanuts");
    expect(res.text).toContain("two dosas");
    expect(res.isLowConfidence).toBe(false);
    expect(res.hasUncertainTerms).toBe(false);
  });

  it("flags low confidence and uncertain speech transcripts conservatively", () => {
    const low = normalizeVoiceTranscript("yes order it", 0.54);
    expect(low.isLowConfidence).toBe(true);

    const unclear = normalizeVoiceTranscript("add [inaudible] dosa", 0.9);
    expect(unclear.hasUncertainTerms).toBe(true);
  });

  it("maps recognition language tags and strips markdown for TTS", () => {
    expect(speechRecognitionLangTag("hi")).toBe("hi-IN");
    expect(speechRecognitionLangTag("hinglish")).toBe("en-IN");
    expect(speechRecognitionLangTag("en")).toBe("en-IN");
    expect(sanitizeTextForSpeech("**Total:** ₹378 | [Menu](https://x)")).toBe(
      "Total: rupees 378 , Menu",
    );
  });

  it("falls back gracefully when Web Speech API is unavailable", () => {
    const adapter = createSttAdapter();
    expect(adapter.kind).toBe("unsupported");
    expect(adapter.isSupported()).toBe(false);
  });

  it("reads group invite tokens strictly from URL hash fragments", () => {
    expect(extractInviteTokenFromHash("#invite=tg_inv_abc123")).toBe("tg_inv_abc123");
    expect(extractInviteTokenFromHash("")).toBeNull();
    expect(extractInviteTokenFromHash("#other=1")).toBeNull();
  });
});
