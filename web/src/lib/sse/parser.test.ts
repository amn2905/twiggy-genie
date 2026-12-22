import { describe, expect, it } from "vitest";
import { SSE_EVENT_TYPES } from "./events";
import { SSEStreamParser } from "./parser";

describe("SSEStreamParser", () => {
  it("parses multiple events inside a single chunk", () => {
    const parser = new SSEStreamParser();
    const raw = [
      "event: message.started",
      'data: {"conversation_id":"c1"}',
      "",
      "event: message.delta",
      'data: {"content":"Hello "}',
      "",
      "event: message.delta",
      'data: {"content":"Genie"}',
      "",
      "",
    ].join("\n");

    const events = parser.push(raw);
    expect(events).toEqual([
      { event: "message.started", data: { conversation_id: "c1" } },
      { event: "message.delta", data: { content: "Hello " } },
      { event: "message.delta", data: { content: "Genie" } },
    ]);
    expect(parser.finish()).toEqual([]);
  });

  it("handles partial lines, CRLF, split JSON, and keep-alive comments", () => {
    const parser = new SSEStreamParser();
    expect(parser.push(": keep-alive\r\n\r\n")).toEqual([]);
    expect(parser.push("event: tool.com")).toEqual([]);
    expect(parser.push("pleted\r\ndata: {\"tool\":\"get_")).toEqual([]);
    const done = parser.push('menu","status":"success"}\r\n\r\n');
    expect(done).toEqual([
      {
        event: "tool.completed",
        data: { tool: "get_menu", status: "success" },
      },
    ]);
  });

  it("accepts all 15 contract events and ignores unknown ones", () => {
    expect(SSE_EVENT_TYPES).toHaveLength(15);
    const parser = new SSEStreamParser();
    const events = parser.push(
      'event: unknown.event\ndata: {"x":1}\n\nevent: order.placed\ndata: {"order_number":"TG-1"}\n\n',
    );
    expect(events).toEqual([
      { event: "order.placed", data: { order_number: "TG-1" } },
    ]);
  });

  it("emits safe error event on malformed JSON", () => {
    const parser = new SSEStreamParser();
    const events = parser.push("event: message.delta\ndata: {broken\n\n");
    expect(events).toHaveLength(1);
    expect(events[0].event).toBe("error");
    expect(events[0].data.code).toBe("SSE_PARSE_ERROR");
  });
});
