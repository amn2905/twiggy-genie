import { isKnownSSEEvent, type ParsedSSEEvent } from "./events";

/**
 * Incremental Server-Sent Events parser for Fetch ReadableStream chunks.
 * Handles:
 * - Multiple events in a single chunk
 * - Events split arbitrarily across chunk boundaries
 * - Multi-line data fields & CRLF line endings
 * - Keep-alive comment lines (`: keep-alive`)
 * - Malformed JSON frames safely skipped without crashing the UI
 */
export class SSEStreamParser {
  private buffer = "";
  private currentEvent: string | null = null;
  private currentDataLines: string[] = [];

  push(chunk: string): ParsedSSEEvent[] {
    this.buffer += chunk;
    const emitted: ParsedSSEEvent[] = [];

    while (true) {
      const nlIdx = this.buffer.indexOf("\n");
      if (nlIdx === -1) break;

      const rawLine = this.buffer.slice(0, nlIdx);
      this.buffer = this.buffer.slice(nlIdx + 1);
      const line = rawLine.endsWith("\r") ? rawLine.slice(0, -1) : rawLine;

      if (line === "") {
        const evt = this.flush();
        if (evt) emitted.push(evt);
        continue;
      }

      if (line.startsWith(":")) {
        continue;
      }

      if (line.startsWith("event:")) {
        this.currentEvent = line.slice("event:".length).trim();
      } else if (line.startsWith("data:")) {
        this.currentDataLines.push(line.slice("data:".length).trimStart());
      }
    }

    return emitted;
  }

  finish(): ParsedSSEEvent[] {
    const emitted: ParsedSSEEvent[] = [];
    if (this.buffer.length > 0) {
      const line = this.buffer.endsWith("\r")
        ? this.buffer.slice(0, -1)
        : this.buffer;
      this.buffer = "";
      if (line.startsWith("event:")) {
        this.currentEvent = line.slice("event:".length).trim();
      } else if (line.startsWith("data:")) {
        this.currentDataLines.push(line.slice("data:".length).trimStart());
      }
    }
    const last = this.flush();
    if (last) emitted.push(last);
    return emitted;
  }

  private flush(): ParsedSSEEvent | null {
    const eventName = this.currentEvent;
    const dataText = this.currentDataLines.join("\n").trim();
    this.currentEvent = null;
    this.currentDataLines = [];

    if (!eventName || !dataText) return null;
    if (!isKnownSSEEvent(eventName)) return null;

    try {
      const parsed = JSON.parse(dataText);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        return { event: eventName, data: parsed as Record<string, unknown> };
      }
      return { event: eventName, data: { value: parsed } };
    } catch {
      return {
        event: "error",
        data: {
          code: "SSE_PARSE_ERROR",
          message: "Received an unreadable stream update.",
        },
      };
    }
  }
}
