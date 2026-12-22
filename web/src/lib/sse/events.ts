export const SSE_EVENT_TYPES = [
  "conversation.created",
  "message.started",
  "message.delta",
  "agent.status",
  "tool.started",
  "tool.completed",
  "tool.failed",
  "clarification.required",
  "order.preview",
  "approval.required",
  "order.confirmation.required",
  "order.placed",
  "order.cancelled",
  "error",
  "message.completed",
] as const;

export type SSEEventType = (typeof SSE_EVENT_TYPES)[number];

const SSE_EVENT_SET = new Set<string>(SSE_EVENT_TYPES);

export interface ParsedSSEEvent {
  event: SSEEventType;
  data: Record<string, unknown>;
}

export function isKnownSSEEvent(name: string): name is SSEEventType {
  return SSE_EVENT_SET.has(name);
}
