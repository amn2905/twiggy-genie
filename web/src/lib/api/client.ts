import { useAuthStore } from "@/stores/authStore";
import type { ApiErrorDetail } from "@/types/api";

export class ApiClientError extends Error {
  status: number;
  code: string;
  requestId?: string | null;
  details?: unknown;

  constructor(
    message: string,
    opts: { status: number; code?: string; requestId?: string | null; details?: unknown },
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = opts.status;
    this.code = opts.code || `HTTP_${opts.status}`;
    this.requestId = opts.requestId;
    this.details = opts.details;
  }
}

export function extractErrorPayload(body: unknown, status: number): ApiErrorDetail {
  if (body && typeof body === "object") {
    const rec = body as Record<string, unknown>;
    const nested = rec.error ?? (rec.detail && typeof rec.detail === "object" ? (rec.detail as Record<string, unknown>).error : undefined);
    if (nested && typeof nested === "object") {
      const err = nested as Record<string, unknown>;
      return {
        code: String(err.code || `HTTP_${status}`),
        message: String(err.message || "Request failed. Please try again."),
        request_id: err.request_id ? String(err.request_id) : null,
        details: err.details,
      };
    }
    if (typeof rec.detail === "string") {
      return { code: `HTTP_${status}`, message: rec.detail };
    }
    if (typeof rec.message === "string") {
      return { code: `HTTP_${status}`, message: rec.message };
    }
  }
  return {
    code: `HTTP_${status}`,
    message: status === 401 ? "Your session has expired. Please sign in again." : "Request failed. Please try again.",
  };
}

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  auth?: boolean;
  timeoutMs?: number;
  signal?: AbortSignal;
}

export function readCsrfCookie(): string | null {
  if (typeof document === "undefined" || !document.cookie) return null;
  for (const part of document.cookie.split(";")) {
    const [k, ...rest] = part.trim().split("=");
    if (k === "twiggy_csrf_token") {
      const val = rest.join("=").trim();
      return val ? decodeURIComponent(val) : null;
    }
  }
  return null;
}

export async function apiRequest<T>(
  baseUrl: string,
  path: string,
  opts: RequestOptions = {},
): Promise<T> {
  const { method = "GET", body, auth = true, timeoutMs = 20_000, signal } = opts;
  const headers: Record<string, string> = {};

  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  if (auth) {
    const state = useAuthStore.getState();
    if (!state.isAuthenticated() && (state.user || state.token)) {
      state.clearSession();
    } else if (state.token && state.isAuthenticated()) {
      headers["Authorization"] = `Bearer ${state.token}`;
    }
  }

  if (method !== "GET") {
    const csrf = readCsrfCookie();
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }

  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort("timeout"), timeoutMs);
  const onExternalAbort = () => controller.abort(signal?.reason);
  if (signal) {
    if (signal.aborted) {
      window.clearTimeout(timer);
      throw new ApiClientError("Request cancelled.", { status: 0, code: "ABORTED" });
    }
    signal.addEventListener("abort", onExternalAbort, { once: true });
  }

  try {
    const resp = await fetch(`${baseUrl}${path}`, {
      method,
      headers,
      credentials: "include",
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    if (resp.status === 204) {
      return undefined as T;
    }

    const contentType = resp.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await resp.json() : await resp.text();

    if (!resp.ok) {
      const err = extractErrorPayload(data, resp.status);
      if (resp.status === 401 && auth) {
        useAuthStore.getState().clearSession();
      }
      throw new ApiClientError(err.message, {
        status: resp.status,
        code: err.code,
        requestId: err.request_id,
        details: err.details,
      });
    }

    return data as T;
  } catch (err) {
    if (err instanceof ApiClientError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      const timedOut = controller.signal.reason === "timeout";
      throw new ApiClientError(
        timedOut ? "The request timed out. Please try again." : "Request cancelled.",
        { status: 0, code: timedOut ? "REQUEST_TIMEOUT" : "ABORTED" },
      );
    }
    throw new ApiClientError("Unable to reach the server. Please check that services are running.", {
      status: 0,
      code: "NETWORK_ERROR",
    });
  } finally {
    window.clearTimeout(timer);
    if (signal) signal.removeEventListener("abort", onExternalAbort);
  }
}
