import { afterEach, describe, expect, it, vi } from "vitest";
import { extractInviteTokenFromHash } from "@/lib/api/groups";
import { normalizeVoiceTranscript, speechRecognitionLangTag } from "@/lib/voice/normalize";
import {
  createSttAdapter,
  mergeRecognitionResults,
  WebSpeechAdapter,
  type SpeechRecognitionLike,
} from "@/lib/voice/stt";
import {
  sanitizeTextForSpeech,
  selectVoiceForLanguage,
  SpeechController,
  type SpeechState,
} from "@/lib/voice/tts";

class MockSpeechRecognition implements SpeechRecognitionLike {
  lang = "";
  continuous = false;
  interimResults = false;
  maxAlternatives = 1;
  onstart: (() => void) | null = null;
  onspeechstart: (() => void) | null = null;
  onspeechend: (() => void) | null = null;
  onresult: ((ev: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string; confidence?: number } }> }) => void) | null = null;
  onerror: ((ev: { error: string }) => void) | null = null;
  onend: (() => void) | null = null;
  startedCount = 0;
  aborted = false;
  stopped = false;
  start() {
    this.startedCount += 1;
    this.onstart?.();
  }
  stop() {
    this.stopped = true;
    this.onend?.();
  }
  abort() {
    this.aborted = true;
    this.onend?.();
  }
}

class MockUtterance {
  text: string;
  lang = "";
  rate = 1;
  voice: SpeechSynthesisVoice | null = null;
  onstart: (() => void) | null = null;
  onend: (() => void) | null = null;
  onerror: ((ev: { error: string }) => void) | null = null;
  constructor(text: string) {
    this.text = text;
  }
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("voice normalization, recognition lifecycle, TTS controller, and invite hashes", () => {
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
    expect(res.isFinalized).toBe(true);
  });

  it("flags low confidence and uncertain speech transcripts conservatively", () => {
    const low = normalizeVoiceTranscript("yes order it", 0.54);
    expect(low.isLowConfidence).toBe(true);
    const unclear = normalizeVoiceTranscript("add [inaudible] dosa", 0.9);
    expect(unclear.hasUncertainTerms).toBe(true);
  });

  it("prevents duplicate finalized concatenation and never overwrites finalized words with interim", () => {
    const finalMap = new Map<number, string>();
    const confMap = new Map<number, number>();

    const r1 = mergeRecognitionResults(finalMap, confMap, {
      resultIndex: 0,
      results: [{ isFinal: true, 0: { transcript: "Mujhe Chaat Hub", confidence: 0.9 } }],
    });
    expect(r1.finalText).toBe("Mujhe Chaat Hub");

    // Overlapping resultIndex window repeats index 0 as final + tries interim on index 0
    const r2 = mergeRecognitionResults(finalMap, confMap, {
      resultIndex: 0,
      results: [
        { isFinal: false, 0: { transcript: "overwritten junk", confidence: 0.2 } },
        { isFinal: true, 0: { transcript: "ka menu dikhao", confidence: 0.85 } },
      ],
    });
    expect(r2.finalText).toBe("Mujhe Chaat Hub ka menu dikhao");
    expect(r2.interimText).toBe("");
    expect(r2.avgConfidence).toBeCloseTo(0.875, 3);
  });

  it("handles WebSpeech lifecycle, unfinalized stop fallback, errors, cancellation, and no auto-restart", () => {
    const instances: MockSpeechRecognition[] = [];
    const Ctor = class extends MockSpeechRecognition {
      constructor() {
        super();
        instances.push(this);
      }
    };
    const adapter = new WebSpeechAdapter(Ctor);
    const onStart = vi.fn();
    const onInterim = vi.fn();
    const onFinal = vi.fn();
    const onError = vi.fn();
    const onEnd = vi.fn();

    adapter.start("en-IN", { onStart, onInterim, onFinal, onError, onEnd });
    const rec = instances[0];
    expect(onStart).toHaveBeenCalledTimes(1);
    expect(rec.continuous).toBe(true);

    // Emit interim only and end abruptly -> preserves text flagged isFinalized=false.
    rec.onresult?.({
      resultIndex: 0,
      results: [{ isFinal: false, 0: { transcript: "ek masala dosa" } }],
    });
    expect(onInterim).toHaveBeenCalledWith("ek masala dosa");
    rec.onend?.();
    expect(onFinal).toHaveBeenCalledTimes(1);
    expect(onFinal.mock.calls[0][0].text).toBe("ek masala dosa");
    expect(onFinal.mock.calls[0][0].isFinalized).toBe(false);
    expect(instances.length).toBe(1); // Never auto-restarts indefinitely.

    // Permission denied reports clear message
    adapter.start("en-IN", { onError, onEnd });
    instances[1].onerror?.({ error: "not-allowed" });
    expect(onError).toHaveBeenCalledWith(
      "not-allowed",
      expect.stringMatching(/Microphone permission was denied/i),
    );

    // Cancel must not emit onFinal
    const onFinalCancel = vi.fn();
    adapter.start("en-IN", { onFinal: onFinalCancel, onEnd });
    instances[2].onresult?.({
      resultIndex: 0,
      results: [{ isFinal: true, 0: { transcript: "discard me" } }],
    });
    adapter.cancel();
    expect(onFinalCancel).not.toHaveBeenCalled();
  });

  it("maps recognition language tags and strips internal IDs, JSON, and tables for TTS", () => {
    expect(speechRecognitionLangTag("hi")).toBe("hi-IN");
    expect(speechRecognitionLangTag("hinglish")).toBe("en-IN");
    expect(speechRecognitionLangTag("en")).toBe("en-IN");

    const cleaned = sanitizeTextForSpeech(
      "Medu Vada (Dish ID D0007) from Chaat Hub (R001).\n| Item | Price |\n|---|---|\n| Vada | ₹286 |\n```json\n{\"token\":\"x\"}\n```\n**Total:** ₹286 [Menu](https://x)",
    );
    expect(cleaned).not.toContain("D0007");
    expect(cleaned).not.toContain("R001");
    expect(cleaned).not.toContain("|");
    expect(cleaned).not.toContain("token");
    expect(cleaned).toContain("286 rupees");
  });

  it("selects best available voice and warns honestly when Hindi voice is missing", () => {
    const enOnly = [{ name: "English India", lang: "en-IN", voiceURI: "en-in-1" } as SpeechSynthesisVoice];
    const hiFallback = selectVoiceForLanguage("hi", "", enOnly);
    expect(hiFallback.voice?.voiceURI).toBe("en-in-1");
    expect(hiFallback.warning).toMatch(/No Hindi voice/i);

    const withHi = [
      ...enOnly,
      { name: "Hindi India", lang: "hi-IN", voiceURI: "hi-in-1" } as SpeechSynthesisVoice,
    ];
    const hiMatch = selectVoiceForLanguage("hi", "", withHi);
    expect(hiMatch.voice?.voiceURI).toBe("hi-in-1");
    expect(hiMatch.warning).toBeNull();
  });

  it("queues ordered sentences without duplicates, supports pause/resume/interrupt/replay, and handles errors", () => {
    const spoken: MockUtterance[] = [];
    const synthMock = {
      getVoices: () => [{ name: "English India", lang: "en-IN", voiceURI: "en-in-1" } as SpeechSynthesisVoice],
      speak: vi.fn((u: MockUtterance) => {
        spoken.push(u);
      }),
      cancel: vi.fn(),
      pause: vi.fn(),
      resume: vi.fn(),
    };
    vi.stubGlobal("speechSynthesis", synthMock);
    vi.stubGlobal("SpeechSynthesisUtterance", MockUtterance);

    const states: SpeechState[] = [];
    const errors: string[] = [];
    const ctrl = new SpeechController({
      onStateChange: (s) => states.push(s),
      onError: (e) => errors.push(e),
    });

    const ok = ctrl.speakMessage(
      "m1",
      "First sentence. First sentence. Second sentence.",
      { autoSpeak: true, muted: false, rate: 1, voiceURI: "" },
      "en",
    );
    expect(ok).toBe(true);
    expect(spoken.length).toBe(1);
    expect(spoken[0].text).toBe("First sentence.");

    ctrl.pause();
    expect(synthMock.pause).toHaveBeenCalledTimes(1);
    ctrl.resume();
    expect(synthMock.resume).toHaveBeenCalledTimes(1);

    // End first sentence -> deduplicated second sentence plays next
    spoken[0].onend?.();
    expect(spoken.length).toBe(2);
    expect(spoken[1].text).toBe("Second sentence.");

    // Interrupt clears queue cleanly
    ctrl.interrupt();
    expect(states).toContain("interrupted");
    expect(ctrl.getState()).toBe("interrupted");

    // Replay uses preserved text & message ID
    ctrl.replayLast({ autoSpeak: true, muted: false, rate: 1, voiceURI: "" });
    expect(ctrl.getActiveMessageId()).toBe("m1");

    // Autoplay blocked error surfaces honestly
    const latest = spoken[spoken.length - 1];
    latest.onerror?.({ error: "not-allowed" });
    expect(ctrl.getState()).toBe("error");
    expect(errors[0]).toMatch(/blocked automatic audio playback/i);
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
