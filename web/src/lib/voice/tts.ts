/**
 * Browser SpeechSynthesis Text-to-Speech (TTS) controller with ordered sentence queue,
 * smart Indian English / Hindi voice matching, interruption, replay, and honest fallbacks.
 * Never claims audio played when speech synthesis fails or lacks support.
 */

export type SpeechLang = "en" | "hi" | "hinglish";
export type SpeechState = "idle" | "speaking" | "paused" | "interrupted" | "error" | "unsupported";

export interface TtsSettings {
  autoSpeak: boolean;
  muted: boolean;
  rate: number; // 0.7 - 1.5
  voiceURI: string;
}

export const DEFAULT_TTS_SETTINGS: TtsSettings = {
  autoSpeak: true,
  muted: false,
  rate: 1.0,
  voiceURI: "",
};

export interface VoiceSelectionResult {
  voice: SpeechSynthesisVoice | null;
  langTag: string;
  warning: string | null;
}

export interface SpeechCallbacks {
  onStateChange?: (state: SpeechState, messageId: string | null) => void;
  onError?: (reason: string) => void;
  onVoiceWarning?: (warning: string | null) => void;
}

export function isTtsSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    "speechSynthesis" in window &&
    typeof SpeechSynthesisUtterance !== "undefined"
  );
}

export function listAvailableVoices(): SpeechSynthesisVoice[] {
  if (!isTtsSupported()) return [];
  try {
    return window.speechSynthesis.getVoices() || [];
  } catch {
    return [];
  }
}

export function selectVoiceForLanguage(
  language: SpeechLang,
  preferredVoiceURI: string,
  voices: SpeechSynthesisVoice[] = listAvailableVoices(),
): VoiceSelectionResult {
  const targetLang = language === "hi" ? "hi-IN" : "en-IN";
  if (preferredVoiceURI) {
    const picked = voices.find((v) => v.voiceURI === preferredVoiceURI);
    if (picked) return { voice: picked, langTag: picked.lang || targetLang, warning: null };
  }

  if (language === "hi") {
    const hiIn = voices.find((v) => v.lang.toLowerCase().startsWith("hi-in"));
    if (hiIn) return { voice: hiIn, langTag: "hi-IN", warning: null };
    const hiAny = voices.find((v) => v.lang.toLowerCase().startsWith("hi"));
    if (hiAny) return { voice: hiAny, langTag: hiAny.lang, warning: null };
    const enIn = voices.find((v) => v.lang.toLowerCase().startsWith("en-in"));
    return {
      voice: enIn || voices.find((v) => v.lang.toLowerCase().startsWith("en")) || null,
      langTag: enIn ? "en-IN" : "hi-IN",
      warning:
        "No Hindi voice is installed on this device. Showing full text; playback uses the closest available voice.",
    };
  }

  // English or Hinglish: prefer en-IN first; for Hinglish note limitation gracefully.
  const enIn = voices.find((v) => v.lang.toLowerCase().startsWith("en-in"));
  if (enIn) {
    return {
      voice: enIn,
      langTag: "en-IN",
      warning:
        language === "hinglish"
          ? null
          : null,
    };
  }
  const enAny = voices.find((v) => v.lang.toLowerCase().startsWith("en"));
  if (enAny) {
    return {
      voice: enAny,
      langTag: enAny.lang || "en-US",
      warning:
        language === "hinglish"
          ? "No Indian English or Hindi voice found; Hinglish pronunciation may sound accented."
          : null,
    };
  }
  return {
    voice: null,
    langTag: targetLang,
    warning: "No matching browser voice is installed; playback uses your system default voice.",
  };
}

export function sanitizeTextForSpeech(
  markdown: string,
  language: SpeechLang = "en",
): string {
  const rupeeWord = language === "hi" ? "रुपये" : "rupees";
  return markdown
    // Remove fenced code blocks / raw JSON dumps completely.
    .replace(/```[\s\S]*?```/g, " ")
    // Drop markdown table separator & full table rows so pipes/headers aren't read aloud.
    .split(/\r?\n/)
    .filter((line) => !(line.trim().startsWith("|") && line.trim().split("|").length >= 3))
    .join(" ")
    .replace(/\|(?:\s|:|-)+\|/g, " ")
    .replace(/\|/g, ", ")
    // Remove parenthetical internal IDs like (Dish ID D0007), (R001), (ref_abc123).
    .replace(
      /\(\s*(?:(?:dish|restaurant|item|order|confirmation|ref(?:erence)?)\s*(?:id)?\s*[:#]?\s*)?(?:[RD]\d{3,6}|ref[_-][A-Za-z0-9]+|tg_[a-z]+_[A-Za-z0-9_\-]+|[0-9a-f]{8}-[0-9a-f-]{27})\s*\)/gi,
      "",
    )
    .replace(/\b(?:dish|restaurant)\s+id\s*[:#]?\s*[RD]\d{3,6}\b/gi, "")
    .replace(/`[^`]*(?:[RD]\d{3,6}|tg_[a-z]+_|ref[_-])[^`]*`/gi, "")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/[`*_#>~]+/g, "")
    .replace(/₹\s*(\d+(?:,\d+)*(?:\.\d+)?)/g, `$1 ${rupeeWord}`)
    .replace(/₹/g, `${rupeeWord} `)
    .replace(/[⚠️✅❌🛒🍽️🎉✨]+/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export function splitIntoSentences(text: string): string[] {
  const clean = text.trim();
  if (!clean) return [];
  const matches = clean.match(/[^.!?।\n]+[.!?।]*/g) || [clean];
  return matches.map((s) => s.trim()).filter(Boolean);
}

/**
 * Ordered sentence-queue SpeechSynthesis controller supporting interruption & replay.
 */
export class SpeechController {
  private queue: string[] = [];
  private seen = new Set<string>();
  private state: SpeechState = "idle";
  private activeMessageId: string | null = null;
  private lastSpokenText = "";
  private lastMessageId = "replay";
  private lastLang: SpeechLang = "en";
  private runToken = 0;

  constructor(private readonly callbacks: SpeechCallbacks = {}) {}

  getState(): SpeechState {
    return this.state;
  }

  getActiveMessageId(): string | null {
    return this.activeMessageId;
  }

  private setState(next: SpeechState, msgId: string | null = this.activeMessageId): void {
    this.state = next;
    this.activeMessageId = next === "idle" || next === "interrupted" || next === "unsupported" ? null : msgId;
    this.callbacks.onStateChange?.(next, this.activeMessageId);
  }

  speakMessage(
    messageId: string,
    text: string,
    settings: TtsSettings,
    language: SpeechLang = "en",
  ): boolean {
    if (!isTtsSupported()) {
      this.setState("unsupported", null);
      this.callbacks.onError?.("Voice playback is not supported in this browser.");
      return false;
    }
    if (settings.muted) {
      this.stop();
      return false;
    }

    const clean = sanitizeTextForSpeech(text, language);
    if (!clean) return false;

    this.interrupt(false);
    this.runToken += 1;
    this.activeMessageId = messageId;
    this.lastMessageId = messageId;
    this.lastSpokenText = clean;
    this.lastLang = language;
    this.seen.clear();
    this.queue = splitIntoSentences(clean).filter((seg) => {
      const key = seg.toLowerCase();
      if (this.seen.has(key)) return false;
      this.seen.add(key);
      return true;
    });

    if (this.queue.length === 0) return false;
    return this.playNext(this.runToken, settings, language);
  }

  replayLast(settings: TtsSettings): boolean {
    if (!this.lastSpokenText) return false;
    return this.speakMessage(
      this.lastMessageId || "replay",
      this.lastSpokenText,
      settings,
      this.lastLang,
    );
  }

  private playNext(token: number, settings: TtsSettings, language: SpeechLang): boolean {
    if (token !== this.runToken) return false;
    const segment = this.queue.shift();
    if (!segment) {
      this.setState("idle", null);
      return true;
    }

    const selection = selectVoiceForLanguage(language, settings.voiceURI);
    this.callbacks.onVoiceWarning?.(selection.warning);

    let utt: SpeechSynthesisUtterance;
    try {
      utt = new SpeechSynthesisUtterance(segment);
    } catch {
      this.setState("error", this.activeMessageId);
      this.callbacks.onError?.("Could not prepare voice playback.");
      return false;
    }

    utt.rate = Math.min(1.5, Math.max(0.7, settings.rate || 1.0));
    utt.lang = selection.langTag;
    if (selection.voice) utt.voice = selection.voice;

    utt.onstart = () => {
      if (token === this.runToken) this.setState("speaking", this.activeMessageId);
    };
    utt.onend = () => {
      if (token !== this.runToken) return;
      if (this.queue.length > 0) {
        this.playNext(token, settings, language);
      } else {
        this.setState("idle", null);
      }
    };
    utt.onerror = (ev) => {
      if (token !== this.runToken) return;
      const errCode = (ev as SpeechSynthesisErrorEvent | undefined)?.error || "synthesis-failed";
      if (errCode === "canceled" || errCode === "interrupted") {
        return;
      }
      this.queue = [];
      this.setState("error", null);
      const msg =
        errCode === "not-allowed"
          ? "Browser blocked automatic audio playback. Tap Replay to hear Genie's reply."
          : "Could not play voice response right now. Full text is still shown above.";
      this.callbacks.onError?.(msg);
    };

    try {
      this.setState("speaking", this.activeMessageId);
      window.speechSynthesis.speak(utt);
      return true;
    } catch {
      this.queue = [];
      this.setState("error", null);
      this.callbacks.onError?.("Speech playback failed. Tap Replay to try again.");
      return false;
    }
  }

  pause(): void {
    if (!isTtsSupported() || this.state !== "speaking") return;
    try {
      window.speechSynthesis.pause();
      this.setState("paused", this.activeMessageId);
    } catch {
      // Ignore pause errors on unsupported engines.
    }
  }

  resume(): void {
    if (!isTtsSupported() || this.state !== "paused") return;
    try {
      window.speechSynthesis.resume();
      this.setState("speaking", this.activeMessageId);
    } catch {
      // Ignore resume errors.
    }
  }

  interrupt(emitState = true): void {
    this.runToken += 1;
    this.queue = [];
    this.seen.clear();
    if (isTtsSupported()) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Ignore cancel errors.
      }
    }
    if (emitState) {
      this.setState(this.state === "speaking" || this.state === "paused" ? "interrupted" : "idle", null);
    }
  }

  stop(): void {
    this.interrupt(false);
    this.setState("idle", null);
  }
}

/** Backwards-compatible one-shot helper used by simpler callers/tests. */
export function speakText(
  text: string,
  settings: TtsSettings,
  opts: {
    language?: SpeechLang;
    onEnd?: () => void;
    onError?: (msg: string) => void;
  } = {},
): boolean {
  const { language = "en", onEnd, onError } = opts;
  const ctrl = new SpeechController({
    onStateChange: (st) => {
      if (st === "idle" || st === "error" || st === "unsupported" || st === "interrupted") {
        onEnd?.();
      }
    },
    onError,
  });
  return ctrl.speakMessage("oneshot", text, settings, language);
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
