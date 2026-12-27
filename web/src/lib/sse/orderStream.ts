import { useEffect, useRef, useState } from "react";
import { ordersApi } from "@/lib/api/orders";
import { env } from "@/lib/env";
import { useAuthStore } from "@/stores/authStore";
import type { OrderDetailResponse, OrderStatus } from "@/types/api";

export type OrderStreamState =
  | "connecting"
  | "live"
  | "reconnecting"
  | "fallback"
  | "completed";

export interface OrderStreamEvent {
  event_id: string;
  sequence: number;
  event_type: string;
  order_id: string;
  previous_status: string | null;
  status: OrderStatus;
  actor: string;
  occurred_at: string;
  message: string;
  eta_minutes: number | null;
  is_terminal: boolean;
}

export const TERMINAL_ORDER_STATUSES = new Set<string>(["DELIVERED", "CANCELLED"]);

export function isTerminalOrderStatus(status?: string | null): boolean {
  if (!status) return false;
  return TERMINAL_ORDER_STATUSES.has(status.toUpperCase());
}

/**
 * Chunk-safe incremental parser for order-tracking SSE frames (`id:`, `event:`, `data:`).
 * Comment lines (`: keepalive`, `: connected`) are ignored cleanly.
 * Malformed JSON payloads are skipped without crashing the stream.
 */
export class OrderSSEParser {
  private buffer = "";
  private currentId: string | null = null;
  private currentEvent: string | null = null;
  private currentDataLines: string[] = [];

  push(chunk: string): OrderStreamEvent[] {
    this.buffer += chunk;
    const out: OrderStreamEvent[] = [];

    while (true) {
      const nlIdx = this.buffer.indexOf("\n");
      if (nlIdx === -1) break;

      const raw = this.buffer.slice(0, nlIdx);
      this.buffer = this.buffer.slice(nlIdx + 1);
      const line = raw.endsWith("\r") ? raw.slice(0, -1) : raw;

      if (line === "") {
        const evt = this.flush();
        if (evt) out.push(evt);
        continue;
      }
      if (line.startsWith(":")) {
        continue;
      }
      if (line.startsWith("id:")) {
        this.currentId = line.slice("id:".length).trim();
      } else if (line.startsWith("event:")) {
        this.currentEvent = line.slice("event:".length).trim();
      } else if (line.startsWith("data:")) {
        this.currentDataLines.push(line.slice("data:".length).trimStart());
      }
    }
    return out;
  }

  finish(): OrderStreamEvent[] {
    const out: OrderStreamEvent[] = [];
    if (this.buffer.length > 0) {
      const line = this.buffer.endsWith("\r") ? this.buffer.slice(0, -1) : this.buffer;
      this.buffer = "";
      if (line.startsWith("id:")) {
        this.currentId = line.slice("id:".length).trim();
      } else if (line.startsWith("event:")) {
        this.currentEvent = line.slice("event:".length).trim();
      } else if (line.startsWith("data:")) {
        this.currentDataLines.push(line.slice("data:".length).trimStart());
      }
    }
    const last = this.flush();
    if (last) out.push(last);
    return out;
  }

  private flush(): OrderStreamEvent | null {
    const id = this.currentId;
    const eventName = this.currentEvent;
    const dataText = this.currentDataLines.join("\n").trim();
    this.currentId = null;
    this.currentEvent = null;
    this.currentDataLines = [];

    if (!dataText) return null;
    if (eventName && eventName !== "order.status_changed" && eventName !== "order.cancelled") {
      return null;
    }

    try {
      const parsed = JSON.parse(dataText) as Partial<OrderStreamEvent>;
      if (!parsed || typeof parsed !== "object" || typeof parsed.status !== "string" || !parsed.order_id) {
        return null;
      }
      const eventId = String(parsed.event_id || id || "").trim();
      if (!eventId) return null;
      const sequence = typeof parsed.sequence === "number" && Number.isFinite(parsed.sequence)
        ? parsed.sequence
        : 0;
      return {
        event_id: eventId,
        sequence,
        event_type: String(parsed.event_type || eventName || "order.status_changed"),
        order_id: String(parsed.order_id),
        previous_status: parsed.previous_status ?? null,
        status: parsed.status.toUpperCase() as OrderStatus,
        actor: String(parsed.actor || "system"),
        occurred_at: String(parsed.occurred_at || new Date().toISOString()),
        message: String(parsed.message || `Order status: ${parsed.status}.`),
        eta_minutes: typeof parsed.eta_minutes === "number" ? parsed.eta_minutes : null,
        is_terminal: Boolean(parsed.is_terminal) || isTerminalOrderStatus(parsed.status),
      };
    } catch {
      return null;
    }
  }
}

export interface SubscribeOrderEventsOptions {
  baseUrl?: string;
  initialLastEventId?: string | null;
  maxRetries?: number;
  baseBackoffMs?: number;
  maxBackoffMs?: number;
  fallbackPollMs?: number;
  fetchImpl?: typeof fetch;
  pollOrder?: (orderId: string) => Promise<OrderDetailResponse>;
  onEvent: (event: OrderStreamEvent) => void;
  onStateChange: (state: OrderStreamState, attempt: number) => void;
  onReconcile?: (order: OrderDetailResponse) => void;
  onPermanentError?: (status: number) => void;
}

/**
 * Fetch-based authenticated SSE subscription for live order tracking.
 * - Sends `Authorization: Bearer <token>` when an in-memory JWT exists AND
 *   `credentials: "include"` so the HttpOnly session cookie works across reloads.
 * - Never appends JWTs to query parameters.
 * - Deduplicates by `event_id` and ignores out-of-order sequences.
 * - Bounded exponential backoff (1s..16s, max 5 retries) before REST fallback (10s).
 * - Immediately stops on terminal state, 401/403/404, logout, or abort.
 */
export function subscribeToOrderEvents(
  orderId: string,
  opts: SubscribeOrderEventsOptions,
): () => void {
  const {
    baseUrl = env.commerceApiUrl,
    maxRetries = 5,
    baseBackoffMs = 1_000,
    maxBackoffMs = 16_000,
    fallbackPollMs = 10_000,
    fetchImpl = fetch,
    pollOrder = ordersApi.getById,
    onEvent,
    onStateChange,
    onReconcile,
    onPermanentError,
  } = opts;

  let stopped = false;
  let lastEventId: string | null = opts.initialLastEventId ?? null;
  let maxSeq = -1;
  const seenIds = new Set<string>();
  let retryCount = 0;
  let currentController: AbortController | null = null;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;
  let fallbackTimer: ReturnType<typeof setInterval> | null = null;
  let currentState: OrderStreamState | null = null;

  const setState = (next: OrderStreamState, attempt = retryCount) => {
    if (stopped && next !== "completed") return;
    if (currentState === next && attempt === retryCount) return;
    currentState = next;
    onStateChange(next, attempt);
  };

  const clearTimers = () => {
    if (retryTimer !== null) {
      clearTimeout(retryTimer);
      retryTimer = null;
    }
    if (fallbackTimer !== null) {
      clearInterval(fallbackTimer);
      fallbackTimer = null;
    }
  };

  const stop = (finalState?: OrderStreamState) => {
    if (stopped) return;
    stopped = true;
    clearTimers();
    if (currentController) {
      currentController.abort();
      currentController = null;
    }
    if (typeof document !== "undefined") {
      document.removeEventListener("visibilitychange", onVisibilityChange);
    }
    if (finalState) {
      currentState = finalState;
      onStateChange(finalState, retryCount);
    }
  };

  const handleIncoming = (evt: OrderStreamEvent): boolean => {
    if (stopped || evt.order_id !== orderId) return false;
    if (seenIds.has(evt.event_id)) return false;
    if (evt.sequence > 0 && maxSeq > 0 && evt.sequence <= maxSeq) return false;

    seenIds.add(evt.event_id);
    if (evt.sequence >= maxSeq) {
      maxSeq = evt.sequence;
      lastEventId = evt.event_id;
    }
    onEvent(evt);
    if (evt.is_terminal || isTerminalOrderStatus(evt.status)) {
      stop("completed");
      return true;
    }
    return false;
  };

  const reconcileOnce = async () => {
    if (stopped) return;
    if (!useAuthStore.getState().isAuthenticated()) {
      stop();
      return;
    }
    try {
      const order = await pollOrder(orderId);
      if (stopped) return;
      onReconcile?.(order);
      if (isTerminalOrderStatus(order.status)) {
        stop("completed");
      }
    } catch {
      // Keep retrying silently on transient poll errors; permanent auth errors handled by apiRequest.
    }
  };

  const startFallback = () => {
    if (stopped || fallbackTimer !== null) return;
    setState("fallback", retryCount);
    void reconcileOnce();
    fallbackTimer = setInterval(() => {
      if (stopped) return;
      if (typeof document !== "undefined" && document.visibilityState === "hidden") {
        return;
      }
      void reconcileOnce();
    }, fallbackPollMs);
  };

  const scheduleReconnect = () => {
    if (stopped) return;
    if (!useAuthStore.getState().isAuthenticated()) {
      stop();
      return;
    }
    if (retryCount >= maxRetries) {
      startFallback();
      return;
    }
    const delay = Math.min(maxBackoffMs, baseBackoffMs * Math.pow(2, retryCount));
    retryCount += 1;
    setState("reconnecting", retryCount);
    retryTimer = setTimeout(() => {
      retryTimer = null;
      void connect();
    }, delay);
  };

  const onVisibilityChange = () => {
    if (stopped || typeof document === "undefined" || document.visibilityState !== "visible") {
      return;
    }
    if (currentState === "fallback") {
      clearTimers();
      retryCount = 0;
      void reconcileOnce();
      void connect();
    } else if (currentState === "reconnecting" && retryTimer !== null) {
      clearTimeout(retryTimer);
      retryTimer = null;
      void connect();
    }
  };

  const connect = async () => {
    if (stopped) return;
    const authState = useAuthStore.getState();
    if (!authState.isAuthenticated()) {
      stop();
      return;
    }

    setState(retryCount === 0 ? "connecting" : "reconnecting", retryCount);
    const controller = new AbortController();
    currentController = controller;

    const headers: Record<string, string> = {
      Accept: "text/event-stream",
    };
    if (authState.token) {
      headers["Authorization"] = `Bearer ${authState.token}`;
    }
    if (lastEventId) {
      headers["Last-Event-ID"] = lastEventId;
    }

    try {
      const resp = await fetchImpl(
        `${baseUrl}/api/orders/${encodeURIComponent(orderId)}/events`,
        {
          method: "GET",
          headers,
          credentials: "include",
          signal: controller.signal,
        },
      );

      if (stopped) return;

      if (resp.status === 401 || resp.status === 403 || resp.status === 404) {
        onPermanentError?.(resp.status);
        stop();
        return;
      }
      if (!resp.ok || !resp.body) {
        scheduleReconnect();
        return;
      }

      const contentType = resp.headers.get("content-type") || "";
      if (!contentType.includes("text/event-stream")) {
        scheduleReconnect();
        return;
      }

      // Only transition to "live" after verified HTTP 200 text/event-stream response.
      retryCount = 0;
      setState("live", 0);

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      const parser = new OrderSSEParser();

      while (!stopped) {
        const { done, value } = await reader.read();
        if (done) break;
        const text = decoder.decode(value, { stream: true });
        for (const evt of parser.push(text)) {
          if (handleIncoming(evt)) {
            await reader.cancel().catch(() => {});
            return;
          }
        }
      }

      const tail = decoder.decode();
      if (tail) {
        for (const evt of parser.push(tail)) {
          if (handleIncoming(evt)) return;
        }
      }
      for (const evt of parser.finish()) {
        if (handleIncoming(evt)) return;
      }

      if (!stopped) {
        scheduleReconnect();
      }
    } catch {
      if (stopped || controller.signal.aborted) return;
      scheduleReconnect();
    } finally {
      if (currentController === controller) {
        currentController = null;
      }
    }
  };

  if (typeof document !== "undefined") {
    document.addEventListener("visibilitychange", onVisibilityChange);
  }
  void connect();

  return () => stop();
}

export interface UseOrderLiveTrackingOptions {
  enabled?: boolean;
  onEvent?: (event: OrderStreamEvent) => void;
  onReconcile?: (order: OrderDetailResponse) => void;
}

export interface UseOrderLiveTrackingResult {
  liveEvent: OrderStreamEvent | null;
  status: OrderStatus | null;
  connectionState: OrderStreamState;
  reconnectAttempt: number;
  lastUpdatedAt: string | null;
}

export function useOrderLiveTracking(
  orderId: string | null | undefined,
  initialStatus: string | null | undefined,
  opts: UseOrderLiveTrackingOptions = {},
): UseOrderLiveTrackingResult {
  const { enabled = true, onEvent, onReconcile } = opts;
  const isAuth = useAuthStore((s) => Boolean(s.user));
  const normalizedInitial = initialStatus ? (initialStatus.toUpperCase() as OrderStatus) : null;
  const alreadyTerminal = isTerminalOrderStatus(normalizedInitial);

  const [liveEvent, setLiveEvent] = useState<OrderStreamEvent | null>(null);
  const [connectionState, setConnectionState] = useState<OrderStreamState>(
    alreadyTerminal ? "completed" : "connecting",
  );
  const [reconnectAttempt, setReconnectAttempt] = useState(0);

  const onEventRef = useRef(onEvent);
  const onReconcileRef = useRef(onReconcile);
  onEventRef.current = onEvent;
  onReconcileRef.current = onReconcile;

  useEffect(() => {
    setLiveEvent(null);
    setReconnectAttempt(0);

    if (!orderId || !enabled || !isAuth) {
      setConnectionState(alreadyTerminal ? "completed" : "connecting");
      return;
    }
    if (alreadyTerminal) {
      setConnectionState("completed");
      return;
    }

    const unsubscribe = subscribeToOrderEvents(orderId, {
      onEvent: (evt) => {
        setLiveEvent(evt);
        onEventRef.current?.(evt);
      },
      onReconcile: (order) => {
        onReconcileRef.current?.(order);
      },
      onStateChange: (state, attempt) => {
        setConnectionState(state);
        setReconnectAttempt(attempt);
      },
    });

    return () => unsubscribe();
  }, [orderId, enabled, isAuth, alreadyTerminal]);

  const effectiveStatus: OrderStatus | null = liveEvent?.status ?? normalizedInitial;
  return {
    liveEvent,
    status: effectiveStatus,
    connectionState: isTerminalOrderStatus(effectiveStatus) ? "completed" : connectionState,
    reconnectAttempt,
    lastUpdatedAt: liveEvent?.occurred_at ?? null,
  };
}
