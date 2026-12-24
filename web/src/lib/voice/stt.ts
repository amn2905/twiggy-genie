/**
 * Modular Speech-to-Text (STT) adapter supporting Web Speech API (free, native)
 * and an optional configurable self-hosted server STT endpoint (disabled by default).
 * Never continuously records without explicit user action and never persists raw audio.
 */

import { env } from "@/lib/env";
import { normalizeVoiceTranscript, type NormalizedTranscript } from "@/lib/voice/normalize";

export interface SttCallbacks {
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

interface SpeechRecognitionResultLike {
  isFinal: boolean;
  0: { transcript: string; confidence?: number };
}

interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: ArrayLike<SpeechRecognitionResultLike>;
}

interface SpeechRecognitionErrorEventLike {
  error: string;
}

interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  start(): void;
  stop(): void;
  abort(): void;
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

export class WebSpeechAdapter implements SpeechToTextAdapter {
  readonly kind = "web_speech" as const;
  private recognition: SpeechRecognitionLike | null = null;
  private cancelled = false;
  private timeoutId: ReturnType<typeof setTimeout> | null = null;

  isSupported(): boolean {
    return getWebSpeechCtor() !== null;
  }

  start(lang: string, callbacks: SttCallbacks): void {
    const Ctor = getWebSpeechCtor();
    if (!Ctor) {
      callbacks.onError?.(
        "STT_UNSUPPORTED",
        "Voice input is not supported in this browser. You can type your request or configure a server STT endpoint.",
      );
      return;
    }
    this.cancel();
    this.cancelled = false;

    const rec = new Ctor();
    rec.lang = lang;
    rec.continuous = false; // Push-to-talk single utterance only.
    rec.interimResults = true;
    rec.maxAlternatives = 1;

    let finalParts: string[] = [];
    let confValues: number[] = [];

    rec.onresult = (ev) => {
      if (this.cancelled) return;
      let interim = "";
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const res = ev.results[i];
        const alt = res[0];
        if (!alt) continue;
        if (res.isFinal) {
          finalParts.push(alt.transcript);
          if (typeof alt.confidence === "number" && alt.confidence > 0) {
            confValues.push(alt.confidence);
          }
        } else {
          interim += alt.transcript;
        }
      }
      const combined = [...finalParts, interim].join(" ").trim();
      if (combined) callbacks.onInterim?.(combined);
    };

    rec.onerror = (ev) => {
      this.clearTimer();
      if (this.cancelled) return;
      const errMap: Record<string, string> = {
        "not-allowed": "Microphone permission was denied. Allow mic access in your browser settings to speak.",
        "service-not-allowed": "Speech recognition service is blocked by browser policy.",
        "no-speech": "No speech detected. Try speaking closer to your microphone.",
        "audio-capture": "No microphone was found on this device.",
        network: "Speech recognition hit a network error. Please try again or type your message.",
      };
      callbacks.onError?.(
        ev.error || "STT_ERROR",
        errMap[ev.error] || "Could not recognize speech. Please try again.",
      );
    };

    rec.onend = () => {
      this.clearTimer();
      this.recognition = null;
      if (!this.cancelled && finalParts.length > 0) {
        const avgConf =
          confValues.length > 0
            ? confValues.reduce((a, b) => a + b, 0) / confValues.length
            : null;
        callbacks.onFinal?.(normalizeVoiceTranscript(finalParts.join(" "), avgConf));
      }
      callbacks.onEnd?.();
    };

    this.recognition = rec;
    // Safety cap: stop single push-to-talk capture after 30 seconds.
    this.timeoutId = setTimeout(() => {
      this.stop();
    }, 30_000);

    try {
      rec.start();
    } catch {
      this.clearTimer();
      this.recognition = null;
      callbacks.onError?.("STT_START_FAILED", "Could not start microphone listening.");
    }
  }

  stop(): void {
    this.clearTimer();
    try {
      this.recognition?.stop();
    } catch {
      // Ignore already-stopped recognition.
    }
  }

  cancel(): void {
    this.cancelled = true;
    this.clearTimer();
    try {
      this.recognition?.abort();
    } catch {
      // Ignore abort errors.
    }
    this.recognition = null;
  }

  private clearTimer(): void {
    if (this.timeoutId !== null) {
      clearTimeout(this.timeoutId);
      this.timeoutId = null;
    }
  }
}

export class ServerSttAdapter implements SpeechToTextAdapter {
  readonly kind = "server_stt" as const;
  private recorder: MediaRecorder | null = null;
  private stream: MediaStream | null = null;
  private cancelled = false;

  constructor(private readonly endpoint: string) {}

  isSupported(): boolean {
    return (
      Boolean(this.endpoint) &&
      typeof navigator !== "undefined" &&
      Boolean(navigator.mediaDevices?.getUserMedia) &&
      typeof MediaRecorder !== "undefined"
    );
  }

  start(lang: string, callbacks: SttCallbacks): void {
    if (!this.isSupported()) {
      callbacks.onError?.("STT_UNSUPPORTED", "Server STT is not available in this browser.");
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
        const rec = new MediaRecorder(stream);
        rec.ondataavailable = (ev) => {
          if (ev.data.size > 0) chunks.push(ev.data);
        };
        rec.onstop = async () => {
          stream.getTracks().forEach((t) => t.stop());
          this.stream = null;
          this.recorder = null;
          if (this.cancelled || chunks.length === 0) {
            callbacks.onEnd?.();
            return;
          }
          try {
            const fd = new FormData();
            fd.append("audio", new Blob(chunks, { type: "audio/webm" }), "utterance.webm");
            fd.append("language", lang);
            const resp = await fetch(this.endpoint, { method: "POST", body: fd });
            if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
            const data = (await resp.json()) as { text?: string; confidence?: number };
            callbacks.onFinal?.(
              normalizeVoiceTranscript(data.text || "", data.confidence ?? null),
            );
          } catch {
            callbacks.onError?.(
              "SERVER_STT_FAILED",
              "Configured speech transcription endpoint failed. Please type your message.",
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

export function createSttAdapter(): SpeechToTextAdapter {
  const web = new WebSpeechAdapter();
  if (web.isSupported()) return web;
  if (env.sttEndpoint) {
    const srv = new ServerSttAdapter(env.sttEndpoint);
    if (srv.isSupported()) return srv;
  }
  return {
    kind: "unsupported",
    isSupported: () => false,
    start: (_lang, callbacks) =>
      callbacks.onError?.(
        "STT_UNSUPPORTED",
        "Voice input is unavailable in this browser. Please type your message or use Chrome/Edge.",
      ),
    stop: () => undefined,
    cancel: () => undefined,
  };
}
