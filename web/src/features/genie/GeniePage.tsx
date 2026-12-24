import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  Compass,
  Loader2,
  LogOut,
  Menu,
  MessageSquare,
  Package,
  Pencil,
  Plus,
  Send,
  Settings,
  ShoppingBag,
  Sparkles,
  Square,
  Trash2,
  User,
  Users,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { BrandLogo } from "@/components/common/BrandLogo";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { LiveCartPanel } from "@/features/cart/LiveCartPanel";
import { OrderPreviewCard } from "@/features/checkout/OrderPreviewCard";
import { ToolExecutionTrace } from "@/features/genie/ToolExecutionTrace";
import { ContextualSuggestionsPanel } from "@/features/genie/ContextualSuggestionsPanel";
import {
  MessageSpeakControls,
  MicButton,
  SpeechSettingsDialog,
  VoiceRecordingBar,
} from "@/features/genie/VoiceControls";
import { authApi } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";
import { genieApi } from "@/lib/api/genie";
import { profileApi } from "@/lib/api/profile";
import { cartApi } from "@/lib/api/restaurants";
import { speechRecognitionLangTag } from "@/lib/voice/normalize";
import { createSttAdapter } from "@/lib/voice/stt";
import { DEFAULT_TTS_SETTINGS, speakText, stopSpeech, type TtsSettings } from "@/lib/voice/tts";
import type { ParsedSSEEvent } from "@/lib/sse/events";
import { useAuthStore } from "@/stores/authStore";
import { useGenieStore, type ChatBubble, type LiveToolStep } from "@/stores/genieStore";
import type { ConversationSummary, LanguagePreference, PreviewSummaryPayload } from "@/types/api";
import { cn, dietLabel, formatInr, formatRelativeTime } from "@/lib/utils";

const SUGGESTED_PROMPTS = [
  "Find spicy vegetarian food under ₹300.",
  "Suggest something Jain-friendly.",
  "Find the best-rated restaurants nearby.",
  "Show me food that arrives within 30 minutes.",
  "I want something without peanuts.",
];

export function GeniePage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const clearSession = useAuthStore((s) => s.clearSession);

  const {
    activeConversationId,
    conversationState,
    messages,
    toolSteps,
    agentStatusMessage,
    isStreaming,
    activePreview,
    activeApproval,
    cartStaleNotice,
    mobileCartOpen,
    mobileSidebarOpen,
    setActiveConversationId,
    setConversationState,
    setMessages,
    appendMessage,
    appendDeltaToAssistant,
    finalizeAssistantMessage,
    setToolSteps,
    upsertToolStart,
    completeTool,
    failTool,
    setAgentStatusMessage,
    setIsStreaming,
    setActivePreview,
    setActiveApproval,
    setCartStaleNotice,
    setMobileCartOpen,
    setMobileSidebarOpen,
    resetForNewChat,
  } = useGenieStore();

  const [draft, setDraft] = useState("");
  const [renameTarget, setRenameTarget] = useState<ConversationSummary | null>(null);
  const [renameText, setRenameText] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<ConversationSummary | null>(null);
  const [languagePref, setLanguagePref] = useState<LanguagePreference>(
    user?.profile.preferred_language || "auto",
  );
  const [speechSettingsOpen, setSpeechSettingsOpen] = useState(false);
  const [ttsSettings, setTtsSettings] = useState<TtsSettings>(DEFAULT_TTS_SETTINGS);
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const [sttSupported] = useState<boolean>(() => createSttAdapter().isSupported());
  const sttRef = useRef<ReturnType<typeof createSttAdapter> | null>(null);
  const [isListening, setIsListening] = useState(false);
  const [interimTranscript, setInterimTranscript] = useState("");
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [voiceMeta, setVoiceMeta] = useState<{ mode: "text" | "voice"; confidence: number | null }>({
    mode: "text",
    confidence: null,
  });
  const [lowVoiceConfidence, setLowVoiceConfidence] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const streamGenRef = useRef(0);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const lastAssistantTextRef = useRef<string>("");
  const lastLanguageRef = useRef<"en" | "hi" | "hinglish">("en");

  const genieHealthQuery = useQuery({
    queryKey: ["genie-health"],
    queryFn: genieApi.health,
    staleTime: 60_000,
    retry: 0,
  });

  const conversationsQuery = useQuery({
    queryKey: ["genie-conversations"],
    queryFn: genieApi.listConversations,
  });

  const cartQuery = useQuery({
    queryKey: ["cart"],
    queryFn: cartApi.get,
  });

  const cartCount = (cartQuery.data?.items ?? []).reduce((s, i) => s + i.quantity, 0);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, toolSteps, activePreview, agentStatusMessage]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
      sttRef.current?.cancel();
      stopSpeech();
    };
  }, []);

  useEffect(() => {
    if (user?.profile.preferred_language) {
      setLanguagePref(user.profile.preferred_language);
    }
  }, [user?.profile.preferred_language]);

  async function handleLanguageChange(next: LanguagePreference) {
    setLanguagePref(next);
    try {
      const updated = await profileApi.update({ preferred_language: next });
      useAuthStore.getState().setUser(updated);
      toast.success(`Language mode: ${next}`);
    } catch {
      // Keep local selection active even if profile sync temporarily fails.
    }
  }

  function startVoiceInput() {
    setVoiceError(null);
    setLowVoiceConfidence(false);
    setInterimTranscript("");
    const adapter = createSttAdapter();
    sttRef.current = adapter;
    setIsListening(true);
    adapter.start(speechRecognitionLangTag(languagePref), {
      onInterim: (text) => setInterimTranscript(text),
      onFinal: (result) => {
        setDraft(result.text);
        setVoiceMeta({ mode: "voice", confidence: result.confidence });
        setLowVoiceConfidence(result.isLowConfidence || result.hasUncertainTerms);
      },
      onError: (_code, msg) => {
        setVoiceError(msg);
        setIsListening(false);
      },
      onEnd: () => {
        setIsListening(false);
        setInterimTranscript("");
      },
    });
  }

  function stopVoiceInput() {
    sttRef.current?.stop();
    setIsListening(false);
  }

  function cancelVoiceInput() {
    sttRef.current?.cancel();
    setIsListening(false);
    setInterimTranscript("");
    setVoiceError(null);
    setLowVoiceConfidence(false);
  }

  const renameMutation = useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) =>
      genieApi.renameConversation(id, title),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["genie-conversations"] });
      setRenameTarget(null);
      toast.success("Conversation renamed");
    },
    onError: (err) => {
      toast.error(err instanceof ApiClientError ? err.message : "Could not rename conversation.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => genieApi.deleteConversation(id),
    onSuccess: (_, deletedId) => {
      qc.invalidateQueries({ queryKey: ["genie-conversations"] });
      if (activeConversationId === deletedId) {
        abortRef.current?.abort();
        streamGenRef.current += 1;
        resetForNewChat();
      }
      setDeleteTarget(null);
      toast.success("Conversation deleted");
    },
    onError: (err) => {
      toast.error(err instanceof ApiClientError ? err.message : "Could not delete conversation.");
    },
  });

  async function openConversation(conversationId: string) {
    abortRef.current?.abort();
    streamGenRef.current += 1;
    setMobileSidebarOpen(false);
    setIsStreaming(false);
    setAgentStatusMessage("Loading conversation...");
    setCartStaleNotice(false);

    try {
      const detail = await genieApi.getConversation(conversationId);
      setActiveConversationId(detail.id);
      setConversationState(detail.state);
      const mappedMsgs: ChatBubble[] = detail.messages.map((m) => ({
        id: m.id,
        role: m.role,
        content: m.content,
        createdAt: m.created_at,
        metadata: m.message_metadata,
      }));
      setMessages(mappedMsgs);

      const mappedSteps: LiveToolStep[] = detail.tool_events.map((e) => ({
        id: e.id,
        tool: e.tool_name,
        status: e.execution_status === "started" ? "running" : e.execution_status,
        summary:
          typeof e.output_summary.result_summary === "string"
            ? e.output_summary.result_summary
            : typeof e.output_summary.total_matches === "number"
              ? `Found ${e.output_summary.total_matches} matching restaurant(s).`
              : typeof e.output_summary.total_dishes === "number"
                ? `Retrieved ${e.output_summary.total_dishes} dish(es).`
                : typeof e.output_summary.final_total_inr === "number"
                  ? `Total ${formatInr(e.output_summary.final_total_inr)}`
                  : typeof e.output_summary.order_number === "string"
                    ? `Order ${e.output_summary.order_number}`
                    : undefined,
        error:
          typeof e.output_summary.message === "string"
            ? e.output_summary.message
            : typeof e.output_summary.reason === "string"
              ? e.output_summary.reason
              : undefined,
        timestamp: e.created_at,
      }));
      setToolSteps(mappedSteps);

      if (detail.pending_action) {
        const preview: PreviewSummaryPayload = {
          ...detail.pending_action.preview_summary,
          confirmation_reference: detail.pending_action.confirmation_reference,
          expires_at: detail.pending_action.expires_at,
        };
        setActivePreview(preview);
        const st = detail.pending_action.approval_state;
        setActiveApproval(
          st === "AWAITING_BUDGET_APPROVAL"
            ? {
                type: "budget_override",
                confirmationReference: detail.pending_action.confirmation_reference,
                savedDefaultBudgetInr: preview.saved_default_budget_inr,
                budgetExcessInr: preview.budget_excess_inr,
                finalTotalInr: preview.final_total_inr,
              }
            : st === "AWAITING_HIGH_VALUE_APPROVAL"
              ? {
                  type: "high_value",
                  confirmationReference: detail.pending_action.confirmation_reference,
                  finalTotalInr: preview.final_total_inr,
                  thresholdInr: preview.high_value_threshold_inr ?? 2000,
                }
              : st === "AWAITING_ORDER_CONFIRMATION"
                ? {
                    type: "final_confirmation",
                    confirmationReference: detail.pending_action.confirmation_reference,
                    finalTotalInr: preview.final_total_inr,
                  }
                : null,
        );
      } else {
        setActivePreview(null);
        setActiveApproval(null);
      }
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Could not load conversation.");
    } finally {
      setAgentStatusMessage(null);
    }
  }

  function handleNewChat() {
    abortRef.current?.abort();
    streamGenRef.current += 1;
    resetForNewChat();
    setMobileSidebarOpen(false);
  }

  async function sendMessage(rawText: string) {
    const text = rawText.trim();
    if (!text || isStreaming) return;

    setDraft("");
    const sendMode = voiceMeta.mode;
    const sendConf = voiceMeta.confidence;
    setVoiceMeta({ mode: "text", confidence: null });
    setLowVoiceConfidence(false);
    lastAssistantTextRef.current = "";
    const currentGen = ++streamGenRef.current;
    const controller = new AbortController();
    abortRef.current = controller;

    const localUserId = `user-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    const assistantStreamId = `assistant-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;

    appendMessage({
      id: localUserId,
      role: "user",
      content: text,
      createdAt: new Date().toISOString(),
    });
    setIsStreaming(true);
    setAgentStatusMessage("Understanding your cravings...");

    let convIdForTurn = activeConversationId;
    let assistantStarted = false;

    const handleEvent = (evt: ParsedSSEEvent) => {
      if (streamGenRef.current !== currentGen) return;
      const d = evt.data;

      switch (evt.event) {
        case "conversation.created": {
          const cid = String(d.conversation_id || "");
          if (cid) {
            convIdForTurn = cid;
            setActiveConversationId(cid);
            qc.invalidateQueries({ queryKey: ["genie-conversations"] });
          }
          break;
        }
        case "message.started":
          setAgentStatusMessage("Thinking...");
          break;
        case "agent.status":
          setAgentStatusMessage(String(d.message || "Working on your request..."));
          break;
        case "message.delta": {
          const chunk = String(d.content ?? "");
          if (chunk) {
            assistantStarted = true;
            lastAssistantTextRef.current += chunk;
            appendDeltaToAssistant(assistantStreamId, chunk);
          }
          break;
        }
        case "tool.started": {
          const tname = String(d.tool || "tool");
          upsertToolStart(tname);
          const friendly: Record<string, string> = {
            search_restaurants: "Searching restaurants...",
            get_menu: "Retrieving restaurant menu...",
            add_to_cart: "Adding item to your cart...",
            view_cart: "Checking your cart...",
            preview_order: "Preparing your order preview...",
            place_order: "Placing your confirmed order...",
            track_order: "Checking live order status...",
            cancel_order: "Cancelling order...",
            approve_budget_override: "Recording budget override approval...",
            approve_high_value: "Recording high-value order approval...",
            update_cart_item: "Updating cart quantity...",
            remove_cart_item: "Removing cart item...",
            clear_cart: "Clearing cart...",
          };
          setAgentStatusMessage(friendly[tname] || `Running ${tname}...`);
          break;
        }
        case "tool.completed": {
          const tname = String(d.tool || "tool");
          completeTool(tname, String(d.result_summary || "Completed."));
          if (
            [
              "add_to_cart",
              "update_cart_item",
              "remove_cart_item",
              "clear_cart",
              "place_order",
            ].includes(tname)
          ) {
            qc.invalidateQueries({ queryKey: ["cart"] });
          }
          break;
        }
        case "tool.failed": {
          const tname = String(d.tool || "tool");
          const blocked = d.status === "blocked";
          failTool(tname, String(d.error || "Tool failed."), blocked);
          break;
        }
        case "clarification.required":
          if (typeof d.state === "string") setConversationState(d.state);
          break;
        case "order.preview": {
          const preview = d as unknown as PreviewSummaryPayload;
          setActivePreview(preview);
          setCartStaleNotice(false);
          qc.invalidateQueries({ queryKey: ["cart"] });
          break;
        }
        case "approval.required": {
          const type =
            d.type === "high_value" ? "high_value" : "budget_override";
          setConversationState(
            type === "high_value"
              ? "AWAITING_HIGH_VALUE_APPROVAL"
              : "AWAITING_BUDGET_APPROVAL",
          );
          setActiveApproval({
            type,
            confirmationReference: String(d.confirmation_reference || ""),
            savedDefaultBudgetInr:
              typeof d.saved_default_budget_inr === "number"
                ? d.saved_default_budget_inr
                : null,
            budgetExcessInr:
              typeof d.budget_excess_inr === "number" ? d.budget_excess_inr : 0,
            finalTotalInr:
              typeof d.final_total_inr === "number" ? d.final_total_inr : undefined,
            thresholdInr:
              typeof d.threshold_inr === "number" ? d.threshold_inr : 2000,
          });
          break;
        }
        case "order.confirmation.required":
          setConversationState("AWAITING_ORDER_CONFIRMATION");
          setActiveApproval({
            type: "final_confirmation",
            confirmationReference: String(d.confirmation_reference || ""),
            finalTotalInr:
              typeof d.final_total_inr === "number" ? d.final_total_inr : undefined,
          });
          break;
        case "order.placed": {
          setConversationState("ORDER_PLACED");
          setActivePreview(null);
          setActiveApproval(null);
          setCartStaleNotice(false);
          qc.invalidateQueries({ queryKey: ["cart"] });
          qc.invalidateQueries({ queryKey: ["orders"] });
          const orderNum = String(d.order_number || "");
          toast.success(`Order ${orderNum} placed!`);
          break;
        }
        case "order.cancelled":
          setConversationState("ORDER_CANCELLED");
          setActivePreview(null);
          setActiveApproval(null);
          qc.invalidateQueries({ queryKey: ["orders"] });
          toast.success("Order cancelled");
          break;
        case "error": {
          const msg = String(d.message || "An error occurred.");
          if (!assistantStarted) {
            appendMessage({
              id: `err-${Date.now()}`,
              role: "system",
              content: msg,
              createdAt: new Date().toISOString(),
              kind: "error",
            });
          }
          toast.error(msg);
          break;
        }
        case "message.completed": {
          if (typeof d.state === "string") setConversationState(d.state);
          finalizeAssistantMessage(assistantStreamId, {
            id: typeof d.message_id === "string" ? d.message_id : assistantStreamId,
          });
          if (
            d.state === "IDLE" &&
            !["approve budget", "approve high-value"].includes(text.toLowerCase())
          ) {
            if (text.toLowerCase() === "cancel") {
              setActivePreview(null);
              setActiveApproval(null);
            }
          }
          if (typeof d.language === "string" && ["en", "hi", "hinglish"].includes(d.language)) {
            lastLanguageRef.current = d.language as "en" | "hi" | "hinglish";
          }
          if (ttsSettings.autoSpeak && !ttsSettings.muted && lastAssistantTextRef.current.trim()) {
            const msgId = typeof d.message_id === "string" ? d.message_id : assistantStreamId;
            setSpeakingMsgId(msgId);
            speakText(lastAssistantTextRef.current, ttsSettings, {
              language: lastLanguageRef.current,
              onEnd: () => setSpeakingMsgId(null),
            });
          }
          setAgentStatusMessage(null);
          qc.invalidateQueries({ queryKey: ["genie-conversations"] });
          break;
        }
      }
    };

    try {
      await genieApi.streamChat(
        {
          conversation_id: convIdForTurn,
          message: text,
          client_request_id: `${Date.now()}`,
          language_preference: languagePref,
          input_mode: sendMode,
          stt_confidence: sendMode === "voice" ? sendConf : null,
        },
        { signal: controller.signal, onEvent: handleEvent },
      );
    } catch (err) {
      if (streamGenRef.current !== currentGen) return;
      if (err instanceof DOMException && err.name === "AbortError") {
        finalizeAssistantMessage(assistantStreamId);
        appendMessage({
          id: `cancel-${Date.now()}`,
          role: "system",
          content: "Response stopped.",
          createdAt: new Date().toISOString(),
        });
      } else if (err instanceof ApiClientError && err.status === 401) {
        clearSession();
        navigate("/login", { replace: true });
      } else {
        const msg =
          err instanceof ApiClientError
            ? err.message
            : "Lost connection while streaming response.";
        appendMessage({
          id: `err-${Date.now()}`,
          role: "system",
          content: msg,
          createdAt: new Date().toISOString(),
          kind: "error",
        });
        toast.error(msg);
      }
    } finally {
      if (streamGenRef.current === currentGen) {
        setIsStreaming(false);
        setAgentStatusMessage(null);
        abortRef.current = null;
      }
    }
  }

  function handleStopStream() {
    abortRef.current?.abort();
    streamGenRef.current += 1;
    setIsStreaming(false);
    setAgentStatusMessage(null);
  }

  async function handleLogout() {
    try {
      await authApi.logout();
    } catch {
      // Ignore already expired token
    }
    clearSession();
    resetForNewChat();
    qc.clear();
    navigate("/login", { replace: true });
  }

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-line px-4 py-3.5">
        <Link to="/" onClick={() => setMobileSidebarOpen(false)}>
          <BrandLogo size="sm" />
        </Link>
        <button
          type="button"
          className="rounded-lg p-1 text-ink-muted hover:bg-cream lg:hidden"
          onClick={() => setMobileSidebarOpen(false)}
          aria-label="Close sidebar"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="p-3">
        <Button className="w-full justify-start" onClick={handleNewChat}>
          <Plus className="h-4 w-4" />
          New conversation
        </Button>
      </div>

      <div className="flex-1 overflow-y-auto px-3 pb-3 space-y-4">
        <div>
          <p className="px-2 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-subtle">
            Recent conversations
          </p>
          {conversationsQuery.isLoading ? (
            <div className="space-y-1.5 px-1">
              <Skeleton className="h-9 w-full" />
              <Skeleton className="h-9 w-full" />
            </div>
          ) : conversationsQuery.isError ? (
            <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-danger">
              Could not load history.{" "}
              <button
                type="button"
                className="underline font-semibold"
                onClick={() => conversationsQuery.refetch()}
              >
                Retry
              </button>
            </div>
          ) : (conversationsQuery.data ?? []).length === 0 ? (
            <p className="px-2 py-2 text-xs text-ink-muted">
              Your conversations will appear here.
            </p>
          ) : (
            <ul className="space-y-1">
              {(conversationsQuery.data ?? []).map((conv) => {
                const active = conv.id === activeConversationId;
                return (
                  <li
                    key={conv.id}
                    className={cn(
                      "group flex items-center justify-between gap-1 rounded-xl px-2.5 py-2 text-sm transition-colors",
                      active ? "bg-brand-50 text-brand-700" : "hover:bg-cream text-ink",
                    )}
                  >
                    <button
                      type="button"
                      className="flex min-w-0 flex-1 items-center gap-2 text-left"
                      onClick={() => openConversation(conv.id)}
                    >
                      <MessageSquare className="h-3.5 w-3.5 shrink-0 opacity-70" />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-xs font-medium">{conv.title}</span>
                        <span className="block text-[10px] text-ink-subtle">
                          {formatRelativeTime(conv.updated_at)}
                        </span>
                      </span>
                    </button>
                    <div className="flex shrink-0 items-center opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity">
                      <button
                        type="button"
                        onClick={() => {
                          setRenameTarget(conv);
                          setRenameText(conv.title);
                        }}
                        className="rounded p-1 text-ink-muted hover:text-ink"
                        aria-label={`Rename ${conv.title}`}
                      >
                        <Pencil className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeleteTarget(conv)}
                        className="rounded p-1 text-ink-muted hover:text-danger"
                        aria-label={`Delete ${conv.title}`}
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <nav className="space-y-1 border-t border-line pt-3" aria-label="Workspace navigation">
          {[
            { to: "/restaurants", label: "Restaurant discovery", icon: Compass },
            { to: "/groups", label: "Group orders", icon: Users },
            { to: "/orders", label: "Order history", icon: Package },
            { to: "/profile", label: "Preferences & profile", icon: User },
            { to: "/settings", label: "Settings", icon: Settings },
          ].map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => setMobileSidebarOpen(false)}
              className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs font-medium text-ink-muted hover:bg-cream hover:text-ink transition-colors"
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>
      </div>

      <div className="border-t border-line p-3">
        <div className="flex items-center justify-between gap-2 rounded-xl bg-cream/70 px-3 py-2">
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold text-ink">{user?.name || "User"}</p>
            <p className="truncate text-[11px] text-ink-muted">
              {dietLabel(user?.profile.diet)}
              {user?.profile.default_budget ? ` · ${formatInr(user.profile.default_budget)}` : ""}
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            onClick={handleLogout}
            aria-label="Sign out"
            title="Sign out"
          >
            <LogOut className="h-4 w-4" />
          </Button>
        </div>
      </div>
    </div>
  );

  const llmNotConfigured = genieHealthQuery.data?.llm_configured === false;

  return (
    <div className="flex h-screen overflow-hidden bg-cream">
      {/* Desktop Left Sidebar */}
      <aside className="hidden w-72 shrink-0 border-r border-line bg-surface lg:block">
        {sidebarContent}
      </aside>

      {/* Mobile Left Sidebar Drawer */}
      {mobileSidebarOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-ink/40"
            onClick={() => setMobileSidebarOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 h-full w-72 bg-surface shadow-xl">
            {sidebarContent}
          </aside>
        </div>
      ) : null}

      {/* Main Chat Column */}
      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-line bg-surface px-4">
          <div className="flex items-center gap-2 min-w-0">
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden"
              onClick={() => setMobileSidebarOpen(true)}
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </Button>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="truncate text-sm font-bold text-ink">Genie Assistant</h1>
                <Badge variant="success" className="hidden sm:inline-flex">
                  {dietLabel(user?.profile.diet)}
                </Badge>
              </div>
              {agentStatusMessage ? (
                <p className="truncate text-[11px] text-brand-600" role="status" aria-live="polite">
                  {agentStatusMessage}
                </p>
              ) : null}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <select
              aria-label="Conversation language"
              value={languagePref}
              onChange={(e) => handleLanguageChange(e.target.value as LanguagePreference)}
              className="h-8 rounded-lg border border-line bg-surface px-2 text-xs text-ink"
            >
              <option value="auto">Auto</option>
              <option value="en">English</option>
              <option value="hi">हिंदी</option>
              <option value="hinglish">Hinglish</option>
            </select>
            <Button
              variant="secondary"
              size="sm"
              className="xl:hidden"
              onClick={() => setMobileCartOpen(true)}
              aria-label={`Open cart (${cartCount} items)`}
            >
              <ShoppingBag className="h-4 w-4" />
              Cart ({cartCount})
            </Button>
          </div>
        </header>

        {llmNotConfigured ? (
          <div className="flex items-start gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900">
            <AlertCircle className="h-4 w-4 shrink-0 text-warning mt-0.5" />
            <p>
              No live LLM API key is configured on Genie Agent yet. Deterministic commands (such as{" "}
              <strong>make it two</strong>, <strong>remove the last item</strong>, <strong>clear cart</strong>,{" "}
              <strong>approve budget</strong>, <strong>approve high-value</strong>, and <strong>confirm</strong>) and restaurant browsing work live.
            </p>
          </div>
        ) : null}

        <div className="flex-1 overflow-y-auto px-4 py-6">
          <div className="mx-auto max-w-3xl space-y-5">
            {messages.length === 0 ? (
              <div className="space-y-6 pt-4">
                <div className="rounded-3xl border border-line bg-surface p-6 text-center shadow-soft sm:p-8">
                  <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-100 text-brand-600">
                    <Sparkles className="h-6 w-6" />
                  </div>
                  <h2 className="text-2xl font-bold tracking-tight text-ink">
                    Hey{user?.name ? `, ${user.name.split(" ")[0]}` : ""}! I&apos;m Genie.
                  </h2>
                  <p className="mt-1.5 text-sm text-ink-muted">
                    What are you craving today? I check every dish against your saved dietary and allergen rules.
                  </p>
                </div>

                <div className="flex flex-wrap justify-center gap-2">
                  {SUGGESTED_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => sendMessage(prompt)}
                      disabled={isStreaming}
                      className="rounded-full border border-line bg-surface px-4 py-2 text-xs font-medium text-ink shadow-sm hover:border-brand-300 hover:bg-brand-50 transition-colors disabled:opacity-50"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>

                <ContextualSuggestionsPanel onAskGenie={(p) => sendMessage(p)} />
              </div>
            ) : null}

            <div className="space-y-4" aria-live="polite">
              {messages.map((msg) => {
                if (msg.role === "user") {
                  return (
                    <div key={msg.id} className="flex justify-end">
                      <div className="max-w-[85%] rounded-2xl rounded-tr-md bg-brand-500 px-4 py-2.5 text-sm text-white shadow-sm">
                        {msg.content}
                      </div>
                    </div>
                  );
                }
                if (msg.role === "system") {
                  return (
                    <div key={msg.id} className="flex justify-center">
                      <div
                        role={msg.kind === "error" ? "alert" : undefined}
                        className={cn(
                          "rounded-xl px-3.5 py-2 text-xs font-medium",
                          msg.kind === "error"
                            ? "border border-red-200 bg-red-50 text-danger"
                            : "border border-line bg-surface text-ink-muted",
                        )}
                      >
                        {msg.content}
                      </div>
                    </div>
                  );
                }
                return (
                  <div key={msg.id} className="flex items-start gap-2.5">
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-brand-100 text-brand-600">
                      <Sparkles className="h-4 w-4" />
                    </div>
                    <div className="min-w-0 max-w-[88%] rounded-2xl rounded-tl-md border border-line bg-surface px-4 py-3 text-sm text-ink shadow-soft prose prose-sm max-w-none prose-p:my-1 prose-ul:my-1 prose-strong:text-ink">
                      {/* Safe Markdown: raw HTML plugins are intentionally omitted */}
                      <ReactMarkdown>{msg.content}</ReactMarkdown>
                      {msg.streaming ? (
                        <span className="ml-1 inline-block h-3 w-1.5 animate-pulse rounded-sm bg-brand-500 align-middle" />
                      ) : (
                        <MessageSpeakControls
                          isActive={speakingMsgId === msg.id}
                          muted={ttsSettings.muted}
                          onSpeak={() => {
                            setSpeakingMsgId(msg.id);
                            speakText(msg.content, ttsSettings, {
                              language: lastLanguageRef.current,
                              onEnd: () => setSpeakingMsgId(null),
                            });
                          }}
                          onToggleMute={() => {
                            if (!ttsSettings.muted) stopSpeech();
                            setTtsSettings((s) => ({ ...s, muted: !s.muted }));
                          }}
                          onOpenSettings={() => setSpeechSettingsOpen(true)}
                        />
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            <ToolExecutionTrace steps={toolSteps} />

            {activePreview ? (
              <OrderPreviewCard
                preview={activePreview}
                conversationState={conversationState}
                approvalPrompt={activeApproval}
                cartStaleNotice={cartStaleNotice}
                disabled={isStreaming}
                onApproveBudget={() => sendMessage("approve budget")}
                onApproveHighValue={() => sendMessage("approve high-value")}
                onConfirmOrder={() => sendMessage("confirm")}
                onCancel={() => sendMessage("cancel")}
                onEditCart={() => setMobileCartOpen(true)}
                onRefreshPreview={() => sendMessage("preview my order")}
              />
            ) : null}

            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Chat Input */}
        <div className="shrink-0 border-t border-line bg-surface px-4 py-3">
          <div className="mx-auto max-w-3xl">
            {(isListening || voiceError || lowVoiceConfidence) ? (
              <VoiceRecordingBar
                interimText={interimTranscript}
                error={voiceError}
                lowConfidence={lowVoiceConfidence}
                onStop={stopVoiceInput}
                onCancel={cancelVoiceInput}
                onRetry={startVoiceInput}
              />
            ) : null}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage(draft);
              }}
              className="flex items-end gap-2"
            >
              <MicButton
                supported={sttSupported}
                listening={isListening}
                disabled={isStreaming}
                onStart={startVoiceInput}
                onStop={stopVoiceInput}
              />
              <Textarea
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    sendMessage(draft);
                  }
                }}
                placeholder="Ask Genie in English, Hindi, or Hinglish—or tap the mic to speak..."
                aria-label="Message Genie"
                rows={1}
                className="max-h-32 resize-none"
                disabled={isStreaming}
              />
              {isStreaming ? (
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  className="h-11 w-11 shrink-0"
                  onClick={handleStopStream}
                  aria-label="Stop generating"
                >
                  <Square className="h-4 w-4 fill-current" />
                </Button>
              ) : (
                <Button
                  type="submit"
                  size="icon"
                  className="h-11 w-11 shrink-0"
                  disabled={!draft.trim()}
                  aria-label="Send message"
                >
                  <Send className="h-4 w-4" />
                </Button>
              )}
            </form>
          </div>
        </div>
      </main>

      {/* Desktop Right Live Cart */}
      <aside className="hidden w-80 shrink-0 border-l border-line bg-surface xl:block">
        <LiveCartPanel
          onRequestPreview={() => sendMessage("preview my order")}
          disablePreview={isStreaming}
        />
      </aside>

      {/* Mobile Slide-Over Live Cart */}
      {mobileCartOpen ? (
        <div className="fixed inset-0 z-50 flex justify-end xl:hidden">
          <div
            className="fixed inset-0 bg-ink/40"
            onClick={() => setMobileCartOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex h-full w-full max-w-sm flex-col bg-surface shadow-xl">
            <div className="flex justify-end px-3 pt-2">
              <button
                type="button"
                className="rounded-lg p-1.5 text-ink-muted hover:bg-cream"
                onClick={() => setMobileCartOpen(false)}
                aria-label="Close cart"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="min-h-0 flex-1">
              <LiveCartPanel
                onRequestPreview={() => {
                  setMobileCartOpen(false);
                  sendMessage("preview my order");
                }}
                disablePreview={isStreaming}
              />
            </div>
          </aside>
        </div>
      ) : null}

      {/* Rename dialog */}
      <Dialog open={Boolean(renameTarget)} onOpenChange={(o) => !o && setRenameTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Rename conversation</DialogTitle>
            <DialogDescription>Give this chat a short, memorable title.</DialogDescription>
          </DialogHeader>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              if (renameTarget && renameText.trim()) {
                renameMutation.mutate({ id: renameTarget.id, title: renameText.trim() });
              }
            }}
          >
            <Input
              value={renameText}
              onChange={(e) => setRenameText(e.target.value)}
              maxLength={160}
              aria-label="Conversation title"
            />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setRenameTarget(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={!renameText.trim() || renameMutation.isPending}>
                {renameMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Save
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      {/* Delete dialog */}
      <Dialog open={Boolean(deleteTarget)} onOpenChange={(o) => !o && setDeleteTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete conversation?</DialogTitle>
            <DialogDescription>
              This removes the chat from your history and invalidates any pending order confirmation linked to it.
            </DialogDescription>
          </DialogHeader>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              Keep chat
            </Button>
            <Button
              variant="destructive"
              onClick={() => deleteTarget && deleteMutation.mutate(deleteTarget.id)}
              disabled={deleteMutation.isPending}
            >
              Delete
            </Button>
          </div>
        </DialogContent>
      </Dialog>
      <SpeechSettingsDialog
        open={speechSettingsOpen}
        onOpenChange={setSpeechSettingsOpen}
        settings={ttsSettings}
        onChange={setTtsSettings}
      />
    </div>
  );
}
