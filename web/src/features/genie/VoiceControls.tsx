import { useEffect, useState } from "react";
import {
  AudioLines,
  MessageSquare,
  Mic,
  MicOff,
  Pause,
  Play,
  RotateCcw,
  Settings2,
  Square,
  Volume2,
  VolumeX,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import {
  isTtsSupported,
  listAvailableVoices,
  type SpeechState,
  type TtsSettings,
} from "@/lib/voice/tts";
import type { VoiceCaptureState, VoiceInteractionMode } from "@/stores/genieStore";
import { cn } from "@/lib/utils";

export function AudioWaveform({ active, color = "brand" }: { active: boolean; color?: "brand" | "danger" }) {
  const barColor = color === "danger" ? "bg-danger" : "bg-brand-500";
  return (
    <span className="inline-flex h-4 items-end gap-0.5" aria-hidden="true">
      {[0.45, 0.9, 0.65, 1, 0.55].map((h, i) => (
        <span
          key={i}
          className={cn(
            "w-0.5 rounded-full transition-all",
            barColor,
            active ? "animate-pulse" : "opacity-40",
          )}
          style={{
            height: active ? `${Math.round(h * 16)}px` : "5px",
            animationDelay: `${i * 90}ms`,
          }}
        />
      ))}
    </span>
  );
}

export function VoiceModeToggle({
  mode,
  onChange,
}: {
  mode: VoiceInteractionMode;
  onChange: (next: VoiceInteractionMode) => void;
}) {
  return (
    <div
      role="group"
      aria-label="Interaction mode"
      className="inline-flex rounded-lg border border-line bg-cream/70 p-0.5 text-[11px] font-medium"
    >
      <button
        type="button"
        onClick={() => onChange("text")}
        aria-pressed={mode === "text"}
        className={cn(
          "inline-flex items-center gap-1 rounded-md px-2 py-1 transition-colors",
          mode === "text" ? "bg-surface text-ink shadow-sm" : "text-ink-muted hover:text-ink",
        )}
      >
        <MessageSquare className="h-3 w-3" />
        <span className="hidden sm:inline">Text</span>
      </button>
      <button
        type="button"
        onClick={() => onChange("voice")}
        aria-pressed={mode === "voice"}
        className={cn(
          "inline-flex items-center gap-1 rounded-md px-2 py-1 transition-colors",
          mode === "voice" ? "bg-brand-500 text-white shadow-sm" : "text-ink-muted hover:text-ink",
        )}
      >
        <AudioLines className="h-3 w-3" />
        <span className="hidden sm:inline">Voice</span>
      </button>
    </div>
  );
}

export function SpeechSettingsDialog({
  open,
  onOpenChange,
  settings,
  onChange,
  serverSttAvailable,
  preferServerStt,
  serverConsentGranted,
  onTogglePreferServerStt,
  onToggleServerConsent,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  settings: TtsSettings;
  onChange: (next: TtsSettings) => void;
  serverSttAvailable: boolean;
  preferServerStt: boolean;
  serverConsentGranted: boolean;
  onTogglePreferServerStt: (val: boolean) => void;
  onToggleServerConsent: (val: boolean) => void;
}) {
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const ttsOk = isTtsSupported();

  useEffect(() => {
    if (!ttsOk) return;
    const load = () => setVoices(listAvailableVoices());
    load();
    window.speechSynthesis.addEventListener?.("voiceschanged", load);
    return () => window.speechSynthesis.removeEventListener?.("voiceschanged", load);
  }, [ttsOk]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Voice & speech settings</DialogTitle>
          <DialogDescription>
            Audio is captured only when you tap the microphone. Twiggy Genie never stores raw audio recordings.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4 pt-2 text-sm">
          {!ttsOk ? (
            <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              Your browser does not support SpeechSynthesis voice output. Text chat continues working normally.
            </p>
          ) : (
            <>
              <label className="flex items-center justify-between gap-3 rounded-xl border border-line bg-cream/40 px-3 py-2.5">
                <span>
                  <span className="block font-medium text-ink">Speak replies in Voice Mode</span>
                  <span className="block text-xs text-ink-muted">
                    Text Mode stays silent unless you click Listen.
                  </span>
                </span>
                <input
                  type="checkbox"
                  checked={settings.autoSpeak}
                  onChange={(e) => onChange({ ...settings, autoSpeak: e.target.checked })}
                  className="h-4 w-4 accent-brand-500"
                />
              </label>

              <label className="flex items-center justify-between gap-3 rounded-xl border border-line bg-cream/40 px-3 py-2.5">
                <span className="font-medium text-ink">Mute audio output</span>
                <input
                  type="checkbox"
                  checked={settings.muted}
                  onChange={(e) => onChange({ ...settings, muted: e.target.checked })}
                  className="h-4 w-4 accent-brand-500"
                />
              </label>

              <div className="space-y-1.5">
                <Label htmlFor="tts-rate">Speech speed ({settings.rate.toFixed(1)}×)</Label>
                <input
                  id="tts-rate"
                  type="range"
                  min={0.7}
                  max={1.4}
                  step={0.1}
                  value={settings.rate}
                  onChange={(e) => onChange({ ...settings, rate: Number(e.target.value) })}
                  className="w-full accent-brand-500"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="tts-voice">Browser voice</Label>
                <select
                  id="tts-voice"
                  value={settings.voiceURI}
                  onChange={(e) => onChange({ ...settings, voiceURI: e.target.value })}
                  className="h-10 w-full rounded-xl border border-line bg-surface px-3 text-xs text-ink"
                >
                  <option value="">Auto-select best available voice</option>
                  {voices.map((v) => (
                    <option key={v.voiceURI} value={v.voiceURI}>
                      {v.name} ({v.lang})
                    </option>
                  ))}
                </select>
                <p className="text-[11px] text-ink-muted">
                  Hindi and Hinglish pronunciation depend on voices installed on your device.
                </p>
              </div>
            </>
          )}

          {serverSttAvailable ? (
            <div className="space-y-2 rounded-xl border border-line bg-cream/40 p-3">
              <p className="text-xs font-semibold text-ink">Enhanced multilingual transcription (optional)</p>
              <label className="flex items-start gap-2 text-xs text-ink-muted">
                <input
                  type="checkbox"
                  checked={serverConsentGranted}
                  onChange={(e) => onToggleServerConsent(e.target.checked)}
                  className="mt-0.5 h-4 w-4 accent-brand-500"
                />
                <span>
                  I consent to sending single recorded utterances over HTTPS to the configured server transcription service (never stored).
                </span>
              </label>
              <label className="flex items-center justify-between gap-3 text-xs text-ink">
                <span>Use server transcription for better Hinglish</span>
                <input
                  type="checkbox"
                  disabled={!serverConsentGranted}
                  checked={preferServerStt && serverConsentGranted}
                  onChange={(e) => onTogglePreferServerStt(e.target.checked)}
                  className="h-4 w-4 accent-brand-500 disabled:opacity-40"
                />
              </label>
            </div>
          ) : null}
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function MicButton({
  supported,
  listening,
  disabled,
  label,
  onStart,
  onStop,
}: {
  supported: boolean;
  listening: boolean;
  disabled: boolean;
  label?: string;
  onStart: () => void;
  onStop: () => void;
}) {
  return (
    <Button
      type="button"
      variant={listening ? "destructive" : "outline"}
      size="icon"
      onClick={listening ? onStop : onStart}
      disabled={disabled || !supported}
      aria-label={label || (listening ? "Stop voice input" : "Start voice input")}
      title={
        !supported
          ? "Voice input not supported in this browser"
          : listening
            ? "Stop recording"
            : "Speak naturally (push-to-talk)"
      }
      className={cn(
        "h-11 w-11 shrink-0 rounded-xl",
        listening && "ring-2 ring-danger/30",
      )}
    >
      {!supported ? <MicOff className="h-4 w-4" /> : listening ? <Square className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
    </Button>
  );
}

export function VoiceRecordingBar({
  captureState,
  languageLabel,
  interimText,
  error,
  lowConfidence,
  unfinalized,
  originalTranscript,
  editedText,
  onStop,
  onCancel,
  onRetry,
}: {
  captureState: VoiceCaptureState;
  languageLabel: string;
  interimText: string;
  error: string | null;
  lowConfidence: boolean;
  unfinalized: boolean;
  originalTranscript: string | null;
  editedText: string;
  onStop: () => void;
  onCancel: () => void;
  onRetry: () => void;
}) {
  if (error) {
    return (
      <div
        role="alert"
        className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
      >
        <span>{error}</span>
        <div className="flex gap-1.5">
          <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs" onClick={onRetry}>
            <RotateCcw className="h-3 w-3" />
            Retry
          </Button>
          <Button type="button" size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={onCancel}>
            Dismiss
          </Button>
        </div>
      </div>
    );
  }

  if (captureState === "RECORDING") {
    return (
      <div
        role="status"
        aria-live="polite"
        className="mb-2 flex items-center justify-between gap-3 rounded-xl border border-brand-200 bg-brand-50 px-3 py-2.5 text-xs text-brand-900"
      >
        <div className="flex min-w-0 items-center gap-2.5">
          <AudioWaveform active color="danger" />
          <div className="min-w-0">
            <p className="font-semibold">Listening · {languageLabel}</p>
            <p className="truncate text-brand-800">
              {interimText || "Speak naturally — tap Done when you finish."}
            </p>
          </div>
        </div>
        <div className="flex shrink-0 gap-1.5">
          <Button type="button" size="sm" variant="secondary" className="h-7 px-2.5 text-xs" onClick={onStop}>
            Stop
          </Button>
          <Button type="button" size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </div>
    );
  }

  if (captureState === "PROCESSING") {
    return (
      <div
        role="status"
        className="mb-2 flex items-center gap-2 rounded-xl border border-line bg-cream/70 px-3 py-2 text-xs text-ink-muted"
      >
        <AudioWaveform active />
        <span>Finalizing transcript...</span>
      </div>
    );
  }

  if (captureState === "TRANSCRIPT_READY") {
    const wasEdited = Boolean(
      originalTranscript && editedText.trim() && originalTranscript.trim() !== editedText.trim(),
    );
    return (
      <div
        className={cn(
          "mb-2 space-y-1 rounded-xl border px-3 py-2 text-xs",
          lowConfidence || unfinalized
            ? "border-amber-200 bg-amber-50 text-amber-900"
            : "border-emerald-200 bg-emerald-50 text-emerald-900",
        )}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span>
            {lowConfidence
              ? "Low confidence — please review or edit the transcript below before sending."
              : unfinalized
                ? "Transcript stopped early — please check every word before sending."
                : "Transcript ready — edit if needed, then press Send."}
          </span>
          <button
            type="button"
            onClick={onCancel}
            className="text-[11px] font-medium underline underline-offset-2"
          >
            Discard
          </button>
        </div>
        {wasEdited ? (
          <p className="text-[11px] opacity-80">
            Heard originally: &ldquo;{originalTranscript}&rdquo;
          </p>
        ) : null}
      </div>
    );
  }

  return null;
}

export function GenieSpeakingBar({
  speechState,
  voiceWarning,
  speechError,
  onPause,
  onResume,
  onStop,
  onReplay,
  onInterruptSpeak,
}: {
  speechState: SpeechState;
  voiceWarning: string | null;
  speechError: string | null;
  onPause: () => void;
  onResume: () => void;
  onStop: () => void;
  onReplay: () => void;
  onInterruptSpeak: () => void;
}) {
  if (speechState === "speaking" || speechState === "paused") {
    return (
      <div
        role="status"
        aria-live="polite"
        className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-brand-200 bg-surface px-3 py-2 text-xs shadow-sm"
      >
        <div className="flex items-center gap-2 text-ink">
          <AudioWaveform active={speechState === "speaking"} />
          <span className="font-semibold">
            {speechState === "paused" ? "Speech paused" : "Genie is speaking..."}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {speechState === "paused" ? (
            <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs" onClick={onResume}>
              <Play className="h-3 w-3" />
              Resume
            </Button>
          ) : (
            <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs" onClick={onPause}>
              <Pause className="h-3 w-3" />
              Pause
            </Button>
          )}
          <Button type="button" size="sm" variant="outline" className="h-7 px-2 text-xs" onClick={onStop}>
            <Square className="h-3 w-3" />
            Stop
          </Button>
          <Button type="button" size="sm" className="h-7 px-2 text-xs" onClick={onInterruptSpeak}>
            <Mic className="h-3 w-3" />
            Speak
          </Button>
        </div>
      </div>
    );
  }

  if (speechError) {
    return (
      <div
        role="status"
        className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
      >
        <span>{speechError}</span>
        <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs" onClick={onReplay}>
          <RotateCcw className="h-3 w-3" />
          Replay
        </Button>
      </div>
    );
  }

  if (voiceWarning) {
    return (
      <div className="mb-2 rounded-xl border border-line bg-cream/60 px-3 py-1.5 text-[11px] text-ink-muted">
        {voiceWarning}
      </div>
    );
  }

  return null;
}

export function MessageSpeakControls({
  isActive,
  speechState,
  muted,
  onSpeak,
  onPause,
  onResume,
  onStop,
  onToggleMute,
  onOpenSettings,
}: {
  isActive: boolean;
  speechState: SpeechState;
  muted: boolean;
  onSpeak: () => void;
  onPause: () => void;
  onResume: () => void;
  onStop: () => void;
  onToggleMute: () => void;
  onOpenSettings: () => void;
}) {
  if (!isTtsSupported()) return null;

  return (
    <div className="mt-2 flex flex-wrap items-center gap-1 text-[11px] text-ink-subtle">
      <button
        type="button"
        onClick={onSpeak}
        className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 hover:bg-cream hover:text-ink"
        aria-label={isActive ? "Replay response aloud" : "Listen to response"}
      >
        {isActive ? <RotateCcw className="h-3 w-3" /> : <Volume2 className="h-3 w-3" />}
        {isActive ? "Replay" : "Listen"}
      </button>
      {isActive && (speechState === "speaking" || speechState === "paused") ? (
        <>
          <button
            type="button"
            onClick={speechState === "paused" ? onResume : onPause}
            className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 hover:bg-cream hover:text-ink"
            aria-label={speechState === "paused" ? "Resume speech" : "Pause speech"}
          >
            {speechState === "paused" ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
            {speechState === "paused" ? "Resume" : "Pause"}
          </button>
          <button
            type="button"
            onClick={onStop}
            className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 hover:bg-cream hover:text-ink"
            aria-label="Stop speech"
          >
            <Square className="h-2.5 w-2.5" />
            Stop
          </button>
        </>
      ) : null}
      <button
        type="button"
        onClick={onToggleMute}
        className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 hover:bg-cream hover:text-ink"
        aria-label={muted ? "Unmute speech" : "Mute speech"}
        title={muted ? "Unmute" : "Mute"}
      >
        {muted ? <VolumeX className="h-3 w-3 text-danger" /> : <Volume2 className="h-3 w-3 opacity-60" />}
      </button>
      <button
        type="button"
        onClick={onOpenSettings}
        className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 hover:bg-cream hover:text-ink"
        aria-label="Speech settings"
      >
        <Settings2 className="h-3 w-3" />
      </button>
    </div>
  );
}
