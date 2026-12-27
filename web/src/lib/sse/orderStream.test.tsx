import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { OrderStatusCard } from "@/features/genie/FoodResponseCards";
import { useAuthStore } from "@/stores/authStore";
import type { OrderDetailResponse } from "@/types/api";
import {
  OrderSSEParser,
  subscribeToOrderEvents,
  type OrderStreamEvent,
  type OrderStreamState,
} from "./orderStream";

function makeStreamResponse(chunks: string[], opts: { status?: number; contentType?: string } = {}) {
  const { status = 200, contentType = "text/event-stream; charset=utf-8" } = opts;
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const c of chunks) {
        controller.enqueue(encoder.encode(c));
      }
      controller.close();
    },
  });
  return new Response(stream, {
    status,
    headers: { "Content-Type": contentType },
  });
}

function makeControlledStream() {
  const encoder = new TextEncoder();
  let controllerRef: ReadableStreamDefaultController<Uint8Array> | null = null;
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      controllerRef = controller;
    },
  });
  return {
    response: new Response(stream, {
      status: 200,
      headers: { "Content-Type": "text/event-stream" },
    }),
    push: (text: string) => controllerRef?.enqueue(encoder.encode(text)),
    close: () => controllerRef?.close(),
  };
}

function setSignedInSession() {
  useAuthStore.getState().setSession({
    access_token: "secret-jwt-value-for-test",
    expires_at: new Date(Date.now() + 60 * 60_000).toISOString(),
    user: {
      id: "user-1",
      name: "Test User",
      email: "test@example.com",
      is_active: true,
      created_at: new Date().toISOString(),
      profile: {
        phone: null,
        default_address: "Test Addr",
        city: "Bengaluru",
        lat: null,
        lng: null,
        diet: "veg",
        allergens: [],
        default_budget: 500,
        updated_at: new Date().toISOString(),
      },
    },
  });
}

describe("OrderSSEParser", () => {
  it("handles chunk boundaries, CRLF, comments, and malformed frames safely", () => {
    const parser = new OrderSSEParser();
    expect(parser.push(": keepalive\r\n\r\n")).toEqual([]);
    expect(parser.push("id: evt_ord_2\r\nevent: order.status_")).toEqual([]);
    expect(parser.push('changed\r\ndata: {"event_id":"evt_ord_2","sequence":2,"order_id":"o1",')).toEqual([]);
    const events = parser.push('"status":"PREPARING","message":"Cooking"}\r\n\r\nevent: order.status_changed\ndata: {bad\n\n');
    expect(events).toHaveLength(1);
    expect(events[0].event_id).toBe("evt_ord_2");
    expect(events[0].status).toBe("PREPARING");
    expect(events[0].sequence).toBe(2);
    expect(events[0].message).toBe("Cooking");
  });
});

describe("subscribeToOrderEvents", () => {
  beforeEach(() => {
    setSignedInSession();
  });

  afterEach(() => {
    useAuthStore.getState().clearSession();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("stays connecting until HTTP 200, passes Authorization header (never query param), deduplicates and rejects out-of-order", async () => {
    const controlled = makeControlledStream();
    let resolveFetch!: (resp: Response) => void;
    const fetchMock = vi.fn<typeof fetch>(() => new Promise((r) => { resolveFetch = r; }));

    const states: OrderStreamState[] = [];
    const received: OrderStreamEvent[] = [];

    const unsub = subscribeToOrderEvents("ord-1", {
      baseUrl: "http://api.test",
      fetchImpl: fetchMock,
      onEvent: (e) => received.push(e),
      onStateChange: (s) => states.push(s),
    });

    expect(states[0]).toBe("connecting");
    expect(states).not.toContain("live");

    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toBe("http://api.test/api/orders/ord-1/events");
    expect(String(url)).not.toContain("token");
    expect(String(url)).not.toContain("secret-jwt");
    expect((init?.headers as Record<string, string>)["Authorization"]).toBe("Bearer secret-jwt-value-for-test");
    expect(init?.credentials).toBe("include");

    await act(async () => {
      resolveFetch(controlled.response);
      await Promise.resolve();
    });
    await waitFor(() => expect(states).toContain("live"));

    await act(async () => {
      controlled.push(
        'id: evt_ord_5\nevent: order.status_changed\ndata: {"event_id":"evt_ord_5","sequence":5,"order_id":"ord-1","status":"PREPARING","message":"Preparing","is_terminal":false}\n\n' +
        'id: evt_ord_5\nevent: order.status_changed\ndata: {"event_id":"evt_ord_5","sequence":5,"order_id":"ord-1","status":"PREPARING","message":"Duplicate","is_terminal":false}\n\n' +
        'id: evt_ord_3\nevent: order.status_changed\ndata: {"event_id":"evt_ord_3","sequence":3,"order_id":"ord-1","status":"ACCEPTED","message":"Stale","is_terminal":false}\n\n' +
        'id: evt_ord_6\nevent: order.status_changed\ndata: {"event_id":"evt_ord_6","sequence":6,"order_id":"ord-1","status":"DELIVERED","message":"Done","is_terminal":true}\n\n',
      );
      await Promise.resolve();
    });

    await waitFor(() => expect(received).toHaveLength(2));
    expect(received.map((e) => e.status)).toEqual(["PREPARING", "DELIVERED"]);
    expect(states[states.length - 1]).toBe("completed");
    unsub();
  });

  it("reconnects with Last-Event-ID and stops permanently on 401", async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        makeStreamResponse([
          'id: evt_ord_10\nevent: order.status_changed\ndata: {"event_id":"evt_ord_10","sequence":10,"order_id":"ord-2","status":"ACCEPTED","message":"Accepted","is_terminal":false}\n\n',
        ]),
      )
      .mockResolvedValueOnce(new Response("unauthorized", { status: 401 }));

    const permanent = vi.fn();
    const unsub = subscribeToOrderEvents("ord-2", {
      baseUrl: "http://api.test",
      baseBackoffMs: 10,
      maxBackoffMs: 20,
      fetchImpl: fetchMock,
      onEvent: () => {},
      onStateChange: () => {},
      onPermanentError: permanent,
    });

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2), { timeout: 2000 });
    expect((fetchMock.mock.calls[1][1]?.headers as Record<string, string>)["Last-Event-ID"]).toBe("evt_ord_10");
    await waitFor(() => expect(permanent).toHaveBeenCalledWith(401));
    unsub();
  });

  it("falls back to REST polling after bounded retries are exhausted", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockRejectedValue(new Error("offline"));
    const pollOrder = vi.fn<(id: string) => Promise<OrderDetailResponse>>().mockResolvedValue({
      id: "ord-3",
      order_number: "TG-3",
      restaurant_id: "r1",
      restaurant_name: "Test Kitchen",
      status: "DELIVERED",
      subtotal: 100,
      delivery_fee: 35,
      service_fee: 0,
      total_amount: 135,
      delivery_address: "Addr",
      eta_minutes: 20,
      estimated_delivery_time: null,
      budget_override_used: false,
      high_value_confirmed: false,
      cancelled_at: null,
      cancellation_reason: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      status_updated_at: new Date().toISOString(),
      items: [],
      status_history: [],
    });

    const states: OrderStreamState[] = [];
    const reconciled = vi.fn();
    const unsub = subscribeToOrderEvents("ord-3", {
      baseUrl: "http://api.test",
      maxRetries: 2,
      baseBackoffMs: 10,
      maxBackoffMs: 20,
      fallbackPollMs: 50,
      fetchImpl: fetchMock,
      pollOrder,
      onEvent: () => {},
      onReconcile: reconciled,
      onStateChange: (s) => states.push(s),
    });

    await waitFor(() => expect(states).toContain("fallback"), { timeout: 2000 });
    await waitFor(() => expect(reconciled).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(states[states.length - 1]).toBe("completed"));
    unsub();
  });
});

describe("OrderStatusCard live updates", () => {
  beforeEach(() => {
    setSignedInSession();
  });

  afterEach(() => {
    useAuthStore.getState().clearSession();
    vi.restoreAllMocks();
  });

  it("updates an active order card in-place without creating duplicate cards", async () => {
    const controlled = makeControlledStream();
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(controlled.response);

    render(
      <MemoryRouter>
        <OrderStatusCard
          order={{
            order_id: "ord-chat-1",
            order_number: "TG-CHAT-1",
            restaurant_name: "Spice Route",
            status: "PLACED",
            total_inr: 250,
            eta_minutes: 25,
          }}
          onRefresh={() => {}}
          disabled={false}
        />
      </MemoryRouter>,
    );

    await waitFor(() => expect(screen.getByTestId("chat-order-stream-badge")).toHaveTextContent("Live"));

    await act(async () => {
      controlled.push(
        'id: evt_ord_2\nevent: order.status_changed\ndata: {"event_id":"evt_ord_2","sequence":2,"order_id":"ord-chat-1","status":"ACCEPTED","message":"Kitchen accepted your order.","eta_minutes":22,"is_terminal":false}\n\n',
      );
      await Promise.resolve();
    });

    await waitFor(() => expect(screen.getByText("accepted")).toBeInTheDocument());
    expect(screen.getByTestId("chat-order-live-message")).toHaveTextContent("Kitchen accepted your order.");
    expect(screen.getByText("ETA: ~22 min")).toBeInTheDocument();
    expect(screen.getAllByTestId("chat-order-status-card")).toHaveLength(1);

    await act(async () => {
      controlled.push(
        'id: evt_ord_3\nevent: order.status_changed\ndata: {"event_id":"evt_ord_3","sequence":3,"order_id":"ord-chat-1","status":"PREPARING","message":"Your food is being prepared.","eta_minutes":18,"is_terminal":false}\n\n',
      );
      await Promise.resolve();
    });

    await waitFor(() => expect(screen.getByText("preparing")).toBeInTheDocument());
    expect(screen.getAllByTestId("chat-order-status-card")).toHaveLength(1);
  });

  it("does not open SSE stream for already terminal order cards", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    render(
      <MemoryRouter>
        <OrderStatusCard
          order={{
            order_id: "ord-done-1",
            order_number: "TG-DONE-1",
            restaurant_name: "Spice Route",
            status: "DELIVERED",
            total_inr: 250,
            eta_minutes: 25,
          }}
          onRefresh={() => {}}
          disabled={false}
        />
      </MemoryRouter>,
    );
    expect(screen.getByTestId("chat-order-stream-badge")).toHaveTextContent("Completed");
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});
