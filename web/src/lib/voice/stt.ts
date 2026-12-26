/**
 * Robust Speech-to-Text (STT) adapters supporting Web Speech API (browser-native)
 * and optional consent-gated server-side multilingual transcription.
 *
 * Key reliability guarantees:
 * - Index-keyed finalized segments prevent duplicate concatenation and never let
 *   interim text overwrite finalized words.
 * - Handles onstart, onspeechstart, onspeechend, onresult, onerror, and onend.
 * - Preserves unfinalized interim text on unexpected end/stop (flagged isFinalized=false)
 *   so users can review and edit before sending.
 * - Never restarts indefinitely and never submits automatically.
 * - Cleans up recognition timers and microphone tracks reliably.
 */

import { env } from "@/lib/env";
import { genieApi } from "@/lib/api/genie";
import { normalizeVoiceTranscript, type NormalizedTranscript } from "@/lib/voice/normalize";

export interface SttCallbacks {
  onStart?: () => void;
  onSpeechStart?: () => void;
  onSpeechEnd?: () => void;
  onInterim?: (text: string) => void;
  onFinal?: (result: NormalizedTranscript) => void;
  onError?: (code: string, message: string) => void;
  onEnd?: () => void;
}

export interface SpeechToTextAdapter {
  readonly kind: "web_speech" | "server_stt" | "unsupported";
  isSupported(): boolean;
  start(lang: string, callbacks: SttCallbacks): void;
  stop(): void;
  cancel(): void;
}

interface SpeechRecognitionAlternativeLike {
  transcript: string;
  confidence?: number;
}

interface SpeechRecognitionResultLike {
  isFinal: boolean;
  0: SpeechRecognitionAlternativeLike;
}

interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: ArrayLike<SpeechRecognitionResultLike>;
}

interface SpeechRecognitionErrorEventLike {
  error: string;
  message?: string;
}

export interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  start(): void;
  stop(): void;
  abort(): void;
  onstart: (() => void) | null;
  onspeechstart: (() => void) | null;
  onspeechend: (() => void) | null;
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null;
  onerror: ((ev: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

function getWebSpeechCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

function joinSegments(parts: Iterable<string>): string {
  return Array.from(parts)
    .map((p) => p.trim())
    .filter(Boolean)
    .join(" ")
    .replace(/\s+/g, " ")
    .trim();
}

export function mergeRecognitionResults(
  finalByIndex: Map<number, string>,
  confByIndex: Map<number, number>,
  ev: SpeechRecognitionEventLike,
): { finalText: string; interimText: string; avgConfidence: number | null } {
  const interimParts: string[] = [];
  const startIdx = Math.max(0, ev.resultIndex || 0);

  for (let i = startIdx; i < ev.results.length; i++) {
    const res = ev.results[i];
    const alt = res?.[0];
    if (!alt || typeof alt.transcript !== "string") continue;
    const cleaned = alt.transcript.trim();
    if (!cleaned) continue;

    if (res.isFinal) {
      // Key by result index so repeated/overlapping onresult windows never duplicate finalized words.
      finalByIndex.set(i, cleaned);
      if (typeof alt.confidence === "number" && Number.isFinite(alt.confidence) && alt.confidence > 0) {
        confByIndex.set(i, alt.confidence);
      }
    } else if (!finalByIndex.has(i)) {
      // Never let interim results overwrite an already finalized index.
      interimParts.push(cleaned);
    }
  }

  const orderedFinal = Array.from(finalByIndex.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([, val]) => val);
  const confVals = Array.from(confByIndex.values());
  const avgConfidence =
    confVals.length > 0 ? confVals.reduce((sum, c) => sum + c, 0) / confVals.length : null;

  return {
    finalText: joinSegments(orderedFinal),
    interimText: joinSegments(interimParts),
    avgConfidence,
  };
}

export class WebSpeechAdapter implements SpeechToTextAdapter {
  readonly kind = "web_speech" as const;
  private recognition: SpeechRecognitionLike | null = null;
  private cancelled = false;
  private finalized = false;
  private timeoutId: ReturnType<typeof setTimeout> | null = null;
  private silenceTimerId: ReturnType<typeof setTimeout> | null = null;

  constructor(private readonly ctorOverride?: SpeechRecognitionCtor) {}

  isSupported(): boolean {
    return (this.ctorOverride ?? getWebSpeechCtor()) !== null;
  }

  start(lang: string, callbacks: SttCallbacks): void {
    const Ctor = this.ctorOverride ?? getWebSpeechCtor();
    if (!Ctor) {
      callbacks.onError?.(
        "STT_UNSUPPORTED",
        "Voice input is not supported in this browser. Try Chrome or Edge, or type your request.",
      );
      callbacks.onEnd?.();
      return;
    }

    this.cancel();
    this.cancelled = false;
    this.finalized = false;

    const rec = new Ctor();
    rec.lang = lang;
    rec.continuous = true; // Allows natural pauses; stopped explicitly or by safety/silence timers.
    rec.interimResults = true;
    rec.maxAlternatives = 1;

    const finalByIndex = new Map<number, string>();
    const confByIndex = new Map<number, number>();
    let lastInterimText = "";
    let sawError = false;

    const resetSilenceTimer = () => {
      this.clearSilenceTimer();
      // Auto-finish after 6s of inactivity once speech has been captured.
      this.silenceTimerId = setTimeout(() => {
        if (finalByIndex.size > 0 || lastInterimText) {
          this.stop();
        }
      }, 6_000);
    };

    const emitBestTranscript = () => {
      if (this.finalized || this.cancelled) return;
      const orderedFinal = Array.from(finalByIndex.entries())
        .sort((a, b) => a[0] - b[0])
        .map(([, v]) => v);
      const finalStr = joinSegments(orderedFinal);
      const combined = joinSegments([finalStr, lastInterimText]);
      if (!combined) return;
      this.finalized = true;
      const confVals = Array.from(confByIndex.values());
      const avgConf =
        confVals.length > 0 ? confVals.reduce((a, b) => a + b, 0) / confVals.length : null;
      const isFullyFinalized = finalByIndex.size > 0 && !lastInterimText;
      callbacks.onFinal?.(normalizeVoiceTranscript(combined, avgConf, isFullyFinalized));
    };

    rec.onstart = () => {
      if (!this.cancelled) callbacks.onStart?.();
    };

    rec.onspeechstart = () => {
      if (!this.cancelled) callbacks.onSpeechStart?.();
    };

    rec.onspeechend = () => {
      if (!this.cancelled) {
        callbacks.onSpeechEnd?.();
        resetSilenceTimer();
      }
    };

    rec.onresult = (ev) => {
      if (this.cancelled) return;
      const merged = mergeRecognitionResults(finalByIndex, confByIndex, ev);
      lastInterimText = merged.interimText;
      const combined = joinSegments([merged.finalText, merged.interimText]);
      if (combined) {
        callbacks.onInterim?.(combined);
        resetSilenceTimer();
      }
    };

    rec.onerror = (ev) => {
      this.clearTimers();
      if (this.cancelled) return;
      sawError = true;
      const errMap: Record<string, string> = {
        "not-allowed":
          "Microphone permission was denied. Allow mic access in your browser settings to speak.",
        "service-not-allowed":
          "Speech recognition service is blocked by browser policy.",
        "no-speech":
          "No speech detected. Please speak closer to your microphone and try again.",
        "audio-capture":
          "No working microphone was found on this device.",
        network:
          "Speech recognition hit a network error. Please try again or type your message.",
        aborted: "Recording stopped.",
      };
      // Preserve any already-captured words if the session failed mid-utterance.
      if (finalByIndex.size > 0 || lastInterimText) {
        emitBestTranscript();
      }
      if (ev.error !== "aborted") {
        callbacks.onError?.(
          ev.error || "STT_ERROR",
          errMap[ev.error] || "Could not recognize speech. Please try again or type your message.",
        );
      }
    };

    rec.onend = () => {
      this.clearTimers();
      this.recognition = null;
      if (!this.cancelled && !this.finalized && (finalByIndex.size > 0 || lastInterimText)) {
        emitBestTranscript();
      } else if (!this.cancelled && !sawError && finalByIndex.size === 0 && !lastInterimText) {
        callbacks.onError?.(
          "no-speech",
          "No speech detected. Try speaking again or edit the message box directly.",
        );
      }
      callbacks.onEnd?.();
    };

    this.recognition = rec;
    // Hard safety cap: single utterance recording stops cleanly after 45 seconds.
    this.timeoutId = setTimeout(() => {
      this.stop();
    }, 45_000);

    try {
      rec.start();
    } catch {
      this.clearTimers();
      this.recognition = null;
      callbacks.onError?.("STT_START_FAILED", "Could not start microphone listening.");
      callbacks.onEnd?.();
    }
  }

  stop(): void {
    this.clearTimers();
    try {
      this.recognition?.stop();
    } catch {
      // Ignore already-stopped recognition.
    }
  }

  cancel(): void {
    this.cancelled = true;
    this.clearTimers();
    try {
      this.recognition?.abort();
    } catch {
      // Ignore abort errors.
    }
    this.recognition = null;
  }

  private clearSilenceTimer(): void {
    if (this.silenceTimerId !== null) {
      clearTimeout(this.silenceTimerId);
      this.silenceTimerId = null;
    }
  }

  private clearTimers(): void {
    if (this.timeoutId !== null) {
      clearTimeout(this.timeoutId);
      this.timeoutId = null;
    }
    this.clearSilenceTimer();
  }
}

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const res = typeof reader.result === "string" ? reader.result : "";
      const comma = res.indexOf(",");
      resolve(comma >= 0 ? res.slice(comma + 1) : res);
    };
    reader.onerror = () => reject(new Error("Could not encode audio clip."));
    reader.readAsDataURL(blob);
  });
}

export class ServerSttAdapter implements SpeechToTextAdapter {
  readonly kind = "server_stt" as const;
  private recorder: MediaRecorder | null = null;
  private stream: MediaStream | null = null;
  private cancelled = false;

  constructor(
    private readonly opts: {
      mode: "genie_proxy" | "external";
      endpoint?: string;
      consentGranted: boolean;
    },
  ) {}

  isSupported(): boolean {
    return (
      typeof navigator !== "undefined" &&
      Boolean(navigator.mediaDevices?.getUserMedia) &&
      typeof MediaRecorder !== "undefined" &&
      (this.opts.mode === "genie_proxy" || Boolean(this.opts.endpoint))
    );
  }

  start(lang: string, callbacks: SttCallbacks): void {
    if (!this.opts.consentGranted) {
      callbacks.onError?.(
        "AUDIO_CONSENT_REQUIRED",
        "Enable audio upload consent in voice settings before using server transcription.",
      );
      callbacks.onEnd?.();
      return;
    }
    if (!this.isSupported()) {
      callbacks.onError?.("STT_UNSUPPORTED", "Server STT is not available in this browser.");
      callbacks.onEnd?.();
      return;
    }
    this.cancel();
    this.cancelled = false;
    const chunks: Blob[] = [];

    navigator.mediaDevices
      .getUserMedia({ audio: true })
      .then((stream) => {
        if (this.cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        this.stream = stream;
        const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
          ? "audio/webm;codecs=opus"
          : MediaRecorder.isTypeSupported("audio/webm")
            ? "audio/webm"
            : "";
        const rec = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
        rec.ondataavailable = (ev) => {
          if (ev.data.size > 0) chunks.push(ev.data);
        };
        rec.onstart = () => {
          if (!this.cancelled) callbacks.onStart?.();
        };
        rec.onstop = async () => {
          stream.getTracks().forEach((t) => t.stop());
          this.stream = null;
          this.recorder = null;
          if (this.cancelled || chunks.length === 0) {
            callbacks.onEnd?.();
            return;
          }
          const finalMime = (mimeType || chunks[0]?.type || "audio/webm").split(";")[0];
          const blob = new Blob(chunks, { type: finalMime });
          try {
            if (this.opts.mode === "genie_proxy") {
              const b64 = await blobToBase64(blob);
              const data = await genieApi.transcribeAudio({
                audio_base64: b64,
                mime_type: finalMime,
                language: lang,
                consent: true,
              });
              callbacks.onFinal?.(
                normalizeVoiceTranscript(data.text || "", data.confidence ?? null, true),
              );
            } else if (this.opts.endpoint) {
              const fd = new FormData();
              fd.append("audio", blob, "utterance.webm");
              fd.append("language", lang);
              const resp = await fetch(this.opts.endpoint, { method: "POST", body: fd });
              if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
              const data = (await resp.json()) as { text?: string; confidence?: number | null };
              callbacks.onFinal?.(
                normalizeVoiceTranscript(data.text || "", data.confidence ?? null, true),
              );
            }
          } catch {
            callbacks.onError?.(
              "SERVER_STT_FAILED",
              "Configured speech transcription service failed. Please use browser voice input or type your message.",
            );
          } finally {
            callbacks.onEnd?.();
          }
        };
        this.recorder = rec;
        rec.start();
      })
      .catch(() => {
        callbacks.onError?.(
          "not-allowed",
          "Microphone permission was denied. Allow mic access to use voice input.",
        );
        callbacks.onEnd?.();
      });
  }

  stop(): void {
    try {
      this.recorder?.stop();
    } catch {
      // Ignore already stopped recorder.
    }
  }

  cancel(): void {
    this.cancelled = true;
    try {
      this.recorder?.stop();
    } catch {
      // Ignore
    }
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.recorder = null;
  }
}

export function createSttAdapter(opts?: {
  preferServerStt?: boolean;
  serverSttAvailable?: boolean;
  serverConsentGranted?: boolean;
}): SpeechToTextAdapter {
  if (opts?.preferServerStt && opts?.serverConsentGranted) {
    if (opts.serverSttAvailable) {
      const proxy = new ServerSttAdapter({ mode: "genie_proxy", consentGranted: true });
      if (proxy.isSupported()) return proxy;
    }
    if (env.sttEndpoint) {
      const ext = new ServerSttAdapter({
        mode: "external",
        endpoint: env.sttEndpoint,
        consentGranted: true,
      });
      if (ext.isSupported()) return ext;
    }
  }
  const web = new WebSpeechAdapter();
  if (web.isSupported()) return web;
  if (env.sttEndpoint && opts?.serverConsentGranted) {
    const srv = new ServerSttAdapter({
      mode: "external",
      endpoint: env.sttEndpoint,
      consentGranted: true,
    });
    if (srv.isSupported()) return srv;
  }
  return {
    kind: "unsupported",
    isSupported: () => false,
    start: (_lang, callbacks) => {
      callbacks.onError?.(
        "STT_UNSUPPORTED",
        "Voice input is unavailable in this browser. Please type your message or use Chrome/Edge.",
      );
      callbacks.onEnd?.();
    },
    stop: () => undefined,
    cancel: () => undefined,
  };
}
