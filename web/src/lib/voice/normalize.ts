/**
 * Safe speech-transcript normalization.
 * Strictly preserves negation, quantities, prices, allergens, diets, and dish/restaurant names.
 */

export const MIN_SAFE_VOICE_CONFIDENCE = 0.7;

export interface NormalizedTranscript {
  text: string;
  confidence: number | null;
  isLowConfidence: boolean;
  hasUncertainTerms: boolean;
}

export function normalizeVoiceTranscript(
  raw: string,
  confidence: number | null = null,
): NormalizedTranscript {
  let text = raw.replace(/\s+/g, " ").trim();

  // Collapse obvious consecutive repeated filler tokens ("um um", "uh uh") without touching meaningful repeats.
  text = text.replace(/\b(um+|uh+|er+|ah+)\b(?:\s+\1\b)+/gi, "$1");
  // Trim leading standalone filler disfluencies only.
  text = text.replace(/^(?:um+|uh+|er+|ah+)[,\s]+/i, "");

  // Normalize spoken rupee expressions conservatively ("rupees 300" / "rs 300" -> "₹300").
  text = text.replace(/\b(?:rupees|rs\.?|inr)\s+(\d{1,6})\b/gi, "₹$1");
  text = text.replace(/(\d{1,6})\s+(?:rupees|rupaye|rs\.?)\b/gi, "₹$1");

  text = text.trim();

  const isLowConfidence =
    confidence !== null && Number.isFinite(confidence) && confidence < MIN_SAFE_VOICE_CONFIDENCE;
  const hasUncertainTerms = /\b(inaudible|unclear|muffled)\b|\?\?\?/i.test(text);

  return {
    text,
    confidence: confidence !== null && Number.isFinite(confidence) ? confidence : null,
    isLowConfidence,
    hasUncertainTerms,
  };
}

export function speechRecognitionLangTag(
  preference: "auto" | "en" | "hi" | "hinglish",
): string {
  switch (preference) {
    case "hi":
      return "hi-IN";
    case "hinglish":
      return "en-IN";
    case "en":
      return "en-IN";
    default:
      return "en-IN";
  }
}
