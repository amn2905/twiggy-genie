/**
 * Browser SpeechSynthesis Text-to-Speech (TTS) adapter with graceful fallbacks.
 * Never claims native Hinglish pronunciation if the browser lacks an Indian/Hindi voice.
 */

export interface TtsSettings {
  autoSpeak: boolean;
  muted: boolean;
  rate: number; // 0.7 - 1.5
  voiceURI: string;
}

export const DEFAULT_TTS_SETTINGS: TtsSettings = {
  autoSpeak: false,
  muted: false,
  rate: 1.0,
  voiceURI: "",
};

export function isTtsSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window && typeof SpeechSynthesisUtterance !== "undefined";
}

export function listAvailableVoices(): SpeechSynthesisVoice[] {
  if (!isTtsSupported()) return [];
  return window.speechSynthesis.getVoices();
}

export function sanitizeTextForSpeech(markdown: string): string {
  return markdown
    .replace(/\|(?:\s|:|-)+\|/g, " ")
    .replace(/\|/g, ", ")
    .replace(/[`*_#>]+/g, "")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/₹/g, "rupees ")
    .replace(/\s+/g, " ")
    .trim();
}

export function speakText(
  text: string,
  settings: TtsSettings,
  opts: {
    language?: "en" | "hi" | "hinglish";
    onEnd?: () => void;
  } = {},
): boolean {
  const { language = "en", onEnd } = opts;
  if (!isTtsSupported() || settings.muted) return false;
  const clean = sanitizeTextForSpeech(text);
  if (!clean) return false;

  window.speechSynthesis.cancel();
  const utt = new SpeechSynthesisUtterance(clean);
  utt.rate = Math.min(1.5, Math.max(0.7, settings.rate || 1.0));
  utt.lang = language === "hi" ? "hi-IN" : "en-IN";

  const voices = listAvailableVoices();
  if (settings.voiceURI) {
    const picked = voices.find((v) => v.voiceURI === settings.voiceURI);
    if (picked) utt.voice = picked;
  } else {
    const preferredLang = language === "hi" ? "hi" : "en-IN";
    const match =
      voices.find((v) => v.lang.toLowerCase().startsWith(preferredLang.toLowerCase())) ||
      voices.find((v) => v.lang.toLowerCase().startsWith("en"));
    if (match) utt.voice = match;
  }

  if (onEnd) {
    utt.onend = onEnd;
    utt.onerror = onEnd;
  }
  window.speechSynthesis.speak(utt);
  return true;
}

export function pauseSpeech(): void {
  if (isTtsSupported()) window.speechSynthesis.pause();
}

export function resumeSpeech(): void {
  if (isTtsSupported()) window.speechSynthesis.resume();
}

export function stopSpeech(): void {
  if (isTtsSupported()) window.speechSynthesis.cancel();
}
