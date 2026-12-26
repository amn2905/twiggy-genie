import { create } from "zustand";
import type { PreviewSummaryPayload } from "@/types/api";

export interface LiveToolStep {
  id: string;
  tool: string;
  status: "waiting" | "running" | "success" | "failed" | "blocked";
  summary?: string;
  error?: string;
  timestamp: string;
}

export interface ChatBubble {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  createdAt: string;
  streaming?: boolean;
  kind?: "normal" | "clarification" | "error" | "order_placed" | "order_cancelled";
  inputMode?: "text" | "voice";
  originalTranscript?: string | null;
  metadata?: Record<string, unknown>;
}

export type VoiceInteractionMode = "text" | "voice";
export type VoiceCaptureState =
  | "IDLE"
  | "RECORDING"
  | "PROCESSING"
  | "TRANSCRIPT_READY"
  | "SUBMITTED"
  | "ERROR";
export type SpeechPlaybackState =
  | "idle"
  | "speaking"
  | "paused"
  | "interrupted"
  | "error"
  | "unsupported";

export interface ActiveApprovalPrompt {
  type: "budget_override" | "high_value" | "final_confirmation";
  confirmationReference: string;
  savedDefaultBudgetInr?: number | null;
  budgetExcessInr?: number;
  finalTotalInr?: number;
  thresholdInr?: number;
}

interface GenieUIState {
  activeConversationId: string | null;
  conversationState: string;
  messages: ChatBubble[];
  toolSteps: LiveToolStep[];
  agentStatusMessage: string | null;
  isStreaming: boolean;
  activePreview: PreviewSummaryPayload | null;
  activeApproval: ActiveApprovalPrompt | null;
  cartStaleNotice: boolean;
  mobileCartOpen: boolean;
  mobileSidebarOpen: boolean;
  voiceMode: VoiceInteractionMode;
  setActiveConversationId: (id: string | null) => void;
  setConversationState: (st: string) => void;
  setMessages: (msgs: ChatBubble[]) => void;
  appendMessage: (msg: ChatBubble) => void;
  appendDeltaToAssistant: (id: string, delta: string) => void;
  finalizeAssistantMessage: (id: string, patch?: Partial<ChatBubble>) => void;
  setToolSteps: (steps: LiveToolStep[]) => void;
  upsertToolStart: (tool: string) => void;
  completeTool: (tool: string, summary: string) => void;
  failTool: (tool: string, error: string, blocked?: boolean) => void;
  setAgentStatusMessage: (msg: string | null) => void;
  setIsStreaming: (val: boolean) => void;
  setActivePreview: (preview: PreviewSummaryPayload | null) => void;
  setActiveApproval: (prompt: ActiveApprovalPrompt | null) => void;
  setCartStaleNotice: (val: boolean) => void;
  setMobileCartOpen: (open: boolean) => void;
  setMobileSidebarOpen: (open: boolean) => void;
  setVoiceMode: (mode: VoiceInteractionMode) => void;
  resetForNewChat: () => void;
}

function loadInitialVoiceMode(): VoiceInteractionMode {
  if (typeof window === "undefined") return "text";
  try {
    return window.sessionStorage.getItem("twiggy_voice_mode") === "voice" ? "voice" : "text";
  } catch {
    return "text";
  }
}

export const useGenieStore = create<GenieUIState>((set) => ({
  activeConversationId: null,
  conversationState: "IDLE",
  messages: [],
  toolSteps: [],
  agentStatusMessage: null,
  isStreaming: false,
  activePreview: null,
  activeApproval: null,
  cartStaleNotice: false,
  mobileCartOpen: false,
  mobileSidebarOpen: false,
  voiceMode: loadInitialVoiceMode(),
  setActiveConversationId: (id) => set({ activeConversationId: id }),
  setConversationState: (st) => set({ conversationState: st }),
  setMessages: (msgs) => set({ messages: msgs }),
  appendMessage: (msg) =>
    set((s) => ({
      messages: s.messages.some((m) => m.id === msg.id)
        ? s.messages
        : [...s.messages, msg],
    })),
  appendDeltaToAssistant: (id, delta) =>
    set((s) => {
      const idx = s.messages.findIndex((m) => m.id === id);
      if (idx === -1) {
        return {
          messages: [
            ...s.messages,
            {
              id,
              role: "assistant",
              content: delta,
              createdAt: new Date().toISOString(),
              streaming: true,
              kind: "normal",
            },
          ],
        };
      }
      const next = [...s.messages];
      next[idx] = { ...next[idx], content: next[idx].content + delta, streaming: true };
      return { messages: next };
    }),
  finalizeAssistantMessage: (id, patch) =>
    set((s) => ({
      messages: s.messages.map((m) =>
        m.id === id ? { ...m, streaming: false, ...patch } : m,
      ),
    })),
  setToolSteps: (steps) => set({ toolSteps: steps }),
  upsertToolStart: (tool) =>
    set((s) => ({
      toolSteps: [
        ...s.toolSteps,
        {
          id: `${tool}-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          tool,
          status: "running",
          timestamp: new Date().toISOString(),
        },
      ],
    })),
  completeTool: (tool, summary) =>
    set((s) => {
      const next = [...s.toolSteps];
      for (let i = next.length - 1; i >= 0; i--) {
        if (next[i].tool === tool && next[i].status === "running") {
          next[i] = { ...next[i], status: "success", summary };
          return { toolSteps: next };
        }
      }
      next.push({
        id: `${tool}-${Date.now()}`,
        tool,
        status: "success",
        summary,
        timestamp: new Date().toISOString(),
      });
      return { toolSteps: next };
    }),
  failTool: (tool, error, blocked = false) =>
    set((s) => {
      const next = [...s.toolSteps];
      for (let i = next.length - 1; i >= 0; i--) {
        if (next[i].tool === tool && next[i].status === "running") {
          next[i] = {
            ...next[i],
            status: blocked ? "blocked" : "failed",
            error,
          };
          return { toolSteps: next };
        }
      }
      next.push({
        id: `${tool}-${Date.now()}`,
        tool,
        status: blocked ? "blocked" : "failed",
        error,
        timestamp: new Date().toISOString(),
      });
      return { toolSteps: next };
    }),
  setAgentStatusMessage: (msg) => set({ agentStatusMessage: msg }),
  setIsStreaming: (val) => set({ isStreaming: val }),
  setActivePreview: (preview) => set({ activePreview: preview }),
  setActiveApproval: (prompt) => set({ activeApproval: prompt }),
  setCartStaleNotice: (val) => set({ cartStaleNotice: val }),
  setMobileCartOpen: (open) => set({ mobileCartOpen: open }),
  setMobileSidebarOpen: (open) => set({ mobileSidebarOpen: open }),
  setVoiceMode: (mode) => {
    try {
      window.sessionStorage.setItem("twiggy_voice_mode", mode);
    } catch {
      // Ignore storage access restrictions.
    }
    set({ voiceMode: mode });
  },
  resetForNewChat: () =>
    set({
      activeConversationId: null,
      conversationState: "IDLE",
      messages: [],
      toolSteps: [],
      agentStatusMessage: null,
      isStreaming: false,
      activePreview: null,
      activeApproval: null,
      cartStaleNotice: false,
    }),
}));
