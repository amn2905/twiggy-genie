/**
 * Safe speech-transcript normalization and language helpers.
 * Strictly preserves negation, quantities, prices, allergens, diets, and dish/restaurant names.
 */

import type { LanguagePreference } from "@/types/api";

export const MIN_SAFE_VOICE_CONFIDENCE = 0.7;

export interface NormalizedTranscript {
  text: string;
  rawText: string;
  confidence: number | null;
  isLowConfidence: boolean;
  hasUncertainTerms: boolean;
  isFinalized: boolean;
}

export const LANGUAGE_OPTIONS: ReadonlyArray<{
  value: LanguagePreference;
  label: string;
  shortLabel: string;
  sttLang: string;
  hint?: string;
}> = [
  {
    value: "auto",
    label: "Auto Detect",
    shortLabel: "Auto",
    sttLang: "en-IN",
    hint: "Best-effort detection. Select Hindi or Hinglish manually if mixed speech looks off.",
  },
  {
    value: "en",
    label: "English (India)",
    shortLabel: "English",
    sttLang: "en-IN",
  },
  {
    value: "hi",
    label: "Hindi (हिंदी)",
    shortLabel: "हिंदी",
    sttLang: "hi-IN",
  },
  {
    value: "hinglish",
    label: "Hinglish",
    shortLabel: "Hinglish",
    sttLang: "en-IN",
    hint: "Browser speech recognition has limited code-switching accuracy; review the transcript before sending.",
  },
];

export function normalizeVoiceTranscript(
  raw: string,
  confidence: number | null = null,
  isFinalized = true,
): NormalizedTranscript {
  const rawText = raw.replace(/\s+/g, " ").trim();
  let text = rawText;

  // Collapse obvious consecutive repeated filler tokens ("um um", "uh uh") without touching meaningful repeats.
  text = text.replace(/\b(um+|uh+|er+|ah+)\b(?:\s+\1\b)+/gi, "$1");
  // Trim leading standalone filler disfluencies only.
  text = text.replace(/^(?:um+|uh+|er+|ah+)[,\s]+/i, "");

  // Normalize spoken rupee expressions conservatively ("rupees 300" / "rs 300" -> "₹300").
  text = text.replace(/\b(?:rupees|rs\.?|inr)\s+(\d{1,6})\b/gi, "₹$1");
  text = text.replace(/(\d{1,6})\s+(?:rupees|rupaye|rs\.?)\b/gi, "₹$1");

  text = text.trim();

  const validConf =
    confidence !== null && Number.isFinite(confidence) ? confidence : null;
  const isLowConfidence = validConf !== null && validConf < MIN_SAFE_VOICE_CONFIDENCE;
  const hasUncertainTerms = /\b(inaudible|unclear|muffled)\b|\?\?\?/i.test(text);

  return {
    text,
    rawText,
    confidence: validConf,
    isLowConfidence,
    hasUncertainTerms,
    isFinalized,
  };
}

export function speechRecognitionLangTag(
  preference: LanguagePreference,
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

export function languageOptionMeta(preference: LanguagePreference) {
  return LANGUAGE_OPTIONS.find((opt) => opt.value === preference) ?? LANGUAGE_OPTIONS[0];
}
