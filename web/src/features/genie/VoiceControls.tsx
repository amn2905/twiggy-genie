import { useEffect, useState } from "react";
import {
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
  pauseSpeech,
  resumeSpeech,
  stopSpeech,
  type TtsSettings,
} from "@/lib/voice/tts";

export function SpeechSettingsDialog({
  open,
  onOpenChange,
  settings,
  onChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  settings: TtsSettings;
  onChange: (next: TtsSettings) => void;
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
            Audio is captured only when you tap the microphone (push-to-talk) and raw recordings are never stored by Twiggy Genie.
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
                  <span className="block font-medium text-ink">Auto-read new replies</span>
                  <span className="block text-xs text-ink-muted">
                    Keep off on shared devices. Never reads private secrets aloud.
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
                <span className="font-medium text-ink">Mute speech</span>
                <input
                  type="checkbox"
                  checked={settings.muted}
                  onChange={(e) => {
                    if (e.target.checked) stopSpeech();
                    onChange({ ...settings, muted: e.target.checked });
                  }}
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
                  Hinglish pronunciation quality depends on voices installed by your OS/browser.
                </p>
              </div>
            </>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function MicButton({
  supported,
  listening,
  disabled,
  onStart,
  onStop,
}: {
  supported: boolean;
  listening: boolean;
  disabled: boolean;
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
      aria-label={listening ? "Stop voice input" : "Start voice input"}
      title={
        !supported
          ? "Voice input not supported in this browser"
          : listening
            ? "Stop recording"
            : "Speak naturally (push-to-talk)"
      }
      className={listening ? "h-11 w-11 shrink-0 rounded-xl animate-pulse" : "h-11 w-11 shrink-0 rounded-xl"}
    >
      {!supported ? <MicOff className="h-4 w-4" /> : listening ? <Square className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
    </Button>
  );
}

export function VoiceRecordingBar({
  interimText,
  error,
  lowConfidence,
  onStop,
  onCancel,
  onRetry,
}: {
  interimText: string;
  error: string | null;
  lowConfidence: boolean;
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
  if (lowConfidence) {
    return (
      <div className="mb-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
        Low speech confidence detected — please review/edit the transcript below before sending.
      </div>
    );
  }
  return (
    <div className="mb-2 flex items-center justify-between gap-2 rounded-xl border border-brand-200 bg-brand-50 px-3 py-2 text-xs text-brand-800">
      <div className="flex min-w-0 items-center gap-2">
        <span className="inline-block h-2 w-2 shrink-0 rounded-full bg-danger animate-ping" />
        <span className="truncate">
          {interimText || "Listening... speak naturally in English, Hindi, or Hinglish."}
        </span>
      </div>
      <div className="flex shrink-0 gap-1.5">
        <Button type="button" size="sm" variant="secondary" className="h-7 px-2 text-xs" onClick={onStop}>
          Done
        </Button>
        <Button type="button" size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

export function MessageSpeakControls({
  isActive,
  muted,
  onSpeak,
  onToggleMute,
  onOpenSettings,
}: {
  isActive: boolean;
  muted: boolean;
  onSpeak: () => void;
  onToggleMute: () => void;
  onOpenSettings: () => void;
}) {
  const [paused, setPaused] = useState(false);
  if (!isTtsSupported()) return null;

  return (
    <div className="mt-1.5 flex items-center gap-1 text-[11px] text-ink-subtle">
      <button
        type="button"
        onClick={() => {
          setPaused(false);
          onSpeak();
        }}
        className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 hover:bg-cream hover:text-ink"
        aria-label="Read response aloud"
      >
        <Volume2 className="h-3 w-3" />
        Listen
      </button>
      {isActive ? (
        <>
          <button
            type="button"
            onClick={() => {
              if (paused) {
                resumeSpeech();
                setPaused(false);
              } else {
                pauseSpeech();
                setPaused(true);
              }
            }}
            className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 hover:bg-cream hover:text-ink"
            aria-label={paused ? "Resume speech" : "Pause speech"}
          >
            {paused ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
            {paused ? "Resume" : "Pause"}
          </button>
          <button
            type="button"
            onClick={() => {
              stopSpeech();
              setPaused(false);
            }}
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
      >
        {muted ? <VolumeX className="h-3 w-3" /> : null}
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
