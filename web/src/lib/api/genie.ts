import { env } from "@/lib/env";
import { useAuthStore } from "@/stores/authStore";
import { SSEStreamParser } from "@/lib/sse/parser";
import type { ParsedSSEEvent } from "@/lib/sse/events";
import type {
  ChatStreamRequest,
  ConversationDetail,
  ConversationSummary,
  GenieHealthResponse,
} from "@/types/api";
import { ApiClientError, apiRequest, extractErrorPayload, readCsrfCookie } from "./client";

export const genieApi = {
  health: () =>
    apiRequest<GenieHealthResponse>(env.genieAgentUrl, "/health", {
      auth: false,
      timeoutMs: 8_000,
    }),

  listConversations: () =>
    apiRequest<ConversationSummary[]>(env.genieAgentUrl, "/api/genie/conversations", {
      method: "GET",
      auth: true,
    }),

  getConversation: (conversationId: string) =>
    apiRequest<ConversationDetail>(
      env.genieAgentUrl,
      `/api/genie/conversations/${encodeURIComponent(conversationId)}`,
      {
        method: "GET",
        auth: true,
      },
    ),

  renameConversation: (conversationId: string, title: string) =>
    apiRequest<ConversationSummary>(
      env.genieAgentUrl,
      `/api/genie/conversations/${encodeURIComponent(conversationId)}`,
      {
        method: "PATCH",
        body: { title },
        auth: true,
      },
    ),

  deleteConversation: (conversationId: string) =>
    apiRequest<void>(
      env.genieAgentUrl,
      `/api/genie/conversations/${encodeURIComponent(conversationId)}`,
      {
        method: "DELETE",
        auth: true,
      },
    ),

  transcribeAudio: (payload: {
    audio_base64: string;
    mime_type: string;
    language?: string | null;
    consent: boolean;
  }) =>
    apiRequest<{
      text: string;
      language: string | null;
      confidence: number | null;
      provider: string;
    }>(env.genieAgentUrl, "/api/genie/stt/transcribe", {
      method: "POST",
      body: payload,
      auth: true,
      timeoutMs: 30_000,
    }),

  /**
   * Streams SSE events from POST /api/genie/chat/stream using Fetch API
   * (supports Authorization: Bearer JWT header, unlike EventSource).
   */
  async streamChat(
    payload: ChatStreamRequest,
    opts: {
      signal?: AbortSignal;
      onEvent: (event: ParsedSSEEvent) => void;
    },
  ): Promise<void> {
    const auth = useAuthStore.getState();
    if (!auth.isAuthenticated()) {
      auth.clearSession();
      throw new ApiClientError("Your session has expired. Please sign in again.", {
        status: 401,
        code: "TOKEN_EXPIRED",
      });
    }

    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    };
    if (auth.token) headers["Authorization"] = `Bearer ${auth.token}`;
    const csrf = readCsrfCookie();
    if (csrf) headers["X-CSRF-Token"] = csrf;

    const resp = await fetch(`${env.genieAgentUrl}/api/genie/chat/stream`, {
      method: "POST",
      headers,
      credentials: "include",
      body: JSON.stringify(payload),
      signal: opts.signal,
    });

    if (!resp.ok) {
      const ct = resp.headers.get("content-type") || "";
      const body = ct.includes("application/json") ? await resp.json() : await resp.text();
      const err = extractErrorPayload(body, resp.status);
      if (resp.status === 401) {
        useAuthStore.getState().clearSession();
      }
      throw new ApiClientError(err.message, {
        status: resp.status,
        code: err.code,
        requestId: err.request_id,
      });
    }

    if (!resp.body) {
      throw new ApiClientError("Streaming response body was empty.", {
        status: 502,
        code: "EMPTY_STREAM",
      });
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder("utf-8");
    const parser = new SSEStreamParser();

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const text = decoder.decode(value, { stream: true });
        for (const evt of parser.push(text)) {
          opts.onEvent(evt);
        }
      }
      const trailing = decoder.decode();
      if (trailing) {
        for (const evt of parser.push(trailing)) {
          opts.onEvent(evt);
        }
      }
      for (const evt of parser.finish()) {
        opts.onEvent(evt);
      }
    } finally {
      reader.releaseLock();
    }
  },
};
