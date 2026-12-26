import { env } from "@/lib/env";
import { ApiClientError, apiRequest, extractErrorPayload, readCsrfCookie } from "@/lib/api/client";
import { useAuthStore } from "@/stores/authStore";
import type {
  ApprovalResponseLike,
  DietType,
  GroupCheckoutPreview,
  GroupInviteMetadata,
  GroupInvitePreview,
  GroupOrderDetail,
  GroupSummaryListItem,
  OrderDetailResponse,
} from "@/types/api";

const MEMBER_TOK_KEY_PREFIX = "twiggy_grp_tok_";

export function saveGroupMemberToken(publicId: string, token: string): void {
  try {
    sessionStorage.setItem(`${MEMBER_TOK_KEY_PREFIX}${publicId}`, token);
  } catch {
    // Ignore storage errors
  }
}

export function getGroupMemberToken(publicId: string): string | null {
  try {
    return sessionStorage.getItem(`${MEMBER_TOK_KEY_PREFIX}${publicId}`);
  } catch {
    return null;
  }
}

export function clearGroupMemberToken(publicId: string): void {
  try {
    sessionStorage.removeItem(`${MEMBER_TOK_KEY_PREFIX}${publicId}`);
  } catch {
    // Ignore
  }
}

/** Extract invite token strictly from URL fragment `#invite=...` (keeps tokens out of access logs). */
export function extractInviteTokenFromHash(hash: string): string | null {
  const cleaned = hash.startsWith("#") ? hash.slice(1) : hash;
  const params = new URLSearchParams(cleaned);
  const tok = params.get("invite");
  return tok && tok.trim() ? tok.trim() : null;
}

async function groupFetch<T>(
  publicId: string,
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const token = useAuthStore.getState().token;
  const memberTok = getGroupMemberToken(publicId);
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (memberTok) headers.set("X-Group-Member-Token", memberTok);
  const method = (init.method || "GET").toUpperCase();
  if (method !== "GET") {
    const csrf = readCsrfCookie();
    if (csrf) headers.set("X-CSRF-Token", csrf);
  }

  const resp = await fetch(`${env.commerceApiUrl}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });
  if (!resp.ok) {
    const ct = resp.headers.get("content-type") || "";
    const body = ct.includes("application/json") ? await resp.json() : await resp.text();
    const err = extractErrorPayload(body, resp.status);
    throw new ApiClientError(err.message, {
      status: resp.status,
      code: err.code,
      requestId: err.request_id,
      details: err.details,
    });
  }
  return (await resp.json()) as T;
}

export const groupsApi = {
  create: (payload: {
    restaurant_id: string;
    title: string;
    group_budget_limit?: number | null;
    participant_limit?: number;
    ordering_deadline_minutes?: number | null;
    invite_expires_minutes?: number;
    invite_usage_limit?: number;
  }) =>
    apiRequest<{ group: GroupOrderDetail; invite_token: string; invite: GroupInviteMetadata }>(
      env.commerceApiUrl,
      "/api/groups",
      { method: "POST", body: payload, auth: true },
    ),

  list: () =>
    apiRequest<GroupSummaryListItem[]>(env.commerceApiUrl, "/api/groups", {
      method: "GET",
      auth: true,
    }),

  get: (publicId: string) =>
    groupFetch<GroupOrderDetail>(publicId, `/api/groups/${encodeURIComponent(publicId)}`),

  previewInvite: async (publicId: string, inviteToken: string): Promise<GroupInvitePreview> => {
    const resp = await fetch(
      `${env.commerceApiUrl}/api/groups/${encodeURIComponent(publicId)}/invite-preview`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ invite_token: inviteToken }),
      },
    );
    if (!resp.ok) {
      const body = await resp.json().catch(() => ({}));
      const err = extractErrorPayload(body, resp.status);
      throw new ApiClientError(err.message, { status: resp.status, code: err.code });
    }
    return (await resp.json()) as GroupInvitePreview;
  },

  join: async (
    publicId: string,
    payload: {
      invite_token: string;
      display_name?: string;
      diet?: DietType;
      allergens?: string[];
    },
  ) => {
    const token = useAuthStore.getState().token;
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (token) headers.Authorization = `Bearer ${token}`;
    const csrf = readCsrfCookie();
    if (csrf) headers["X-CSRF-Token"] = csrf;
    const resp = await fetch(
      `${env.commerceApiUrl}/api/groups/${encodeURIComponent(publicId)}/join`,
      { method: "POST", headers, credentials: "include", body: JSON.stringify(payload) },
    );
    if (!resp.ok) {
      const body = await resp.json().catch(() => ({}));
      const err = extractErrorPayload(body, resp.status);
      throw new ApiClientError(err.message, { status: resp.status, code: err.code });
    }
    return (await resp.json()) as {
      group: GroupOrderDetail;
      member_id: string;
      role: "HOST" | "MEMBER" | "GUEST";
      member_token: string | null;
    };
  },

  rotateInvite: (publicId: string, expires_minutes = 120, usage_limit = 10) =>
    apiRequest<{ invite_token: string; invite: GroupInviteMetadata }>(
      env.commerceApiUrl,
      `/api/groups/${encodeURIComponent(publicId)}/invite`,
      { method: "POST", body: { expires_minutes, usage_limit }, auth: true },
    ),

  revokeInvite: (publicId: string, inviteId: string) =>
    apiRequest<GroupInviteMetadata>(
      env.commerceApiUrl,
      `/api/groups/${encodeURIComponent(publicId)}/invite/${encodeURIComponent(inviteId)}`,
      { method: "DELETE", auth: true },
    ),

  removeMember: (publicId: string, memberId: string) =>
    apiRequest<GroupOrderDetail>(
      env.commerceApiUrl,
      `/api/groups/${encodeURIComponent(publicId)}/members/${encodeURIComponent(memberId)}`,
      { method: "DELETE", auth: true },
    ),

  addItem: (publicId: string, dish_id: string, quantity = 1) =>
    groupFetch<GroupOrderDetail>(publicId, `/api/groups/${encodeURIComponent(publicId)}/items`, {
      method: "POST",
      body: JSON.stringify({ dish_id, quantity }),
    }),

  updateItem: (publicId: string, itemId: string, quantity: number) =>
    groupFetch<GroupOrderDetail>(
      publicId,
      `/api/groups/${encodeURIComponent(publicId)}/items/${encodeURIComponent(itemId)}`,
      { method: "PATCH", body: JSON.stringify({ quantity }) },
    ),

  deleteItem: (publicId: string, itemId: string) =>
    groupFetch<GroupOrderDetail>(
      publicId,
      `/api/groups/${encodeURIComponent(publicId)}/items/${encodeURIComponent(itemId)}`,
      { method: "DELETE" },
    ),

  lock: (publicId: string) =>
    apiRequest<GroupOrderDetail>(
      env.commerceApiUrl,
      `/api/groups/${encodeURIComponent(publicId)}/lock`,
      { method: "POST", auth: true },
    ),

  cancel: (publicId: string) =>
    apiRequest<GroupOrderDetail>(
      env.commerceApiUrl,
      `/api/groups/${encodeURIComponent(publicId)}/cancel`,
      { method: "POST", auth: true },
    ),

  previewCheckout: (publicId: string, delivery_address?: string) =>
    apiRequest<GroupCheckoutPreview>(
      env.commerceApiUrl,
      `/api/groups/${encodeURIComponent(publicId)}/checkout/preview`,
      { method: "POST", body: { delivery_address: delivery_address || null }, auth: true },
    ),

  approveBudget: (publicId: string, confirmation_id: string) =>
    apiRequest<ApprovalResponseLike>(
      env.commerceApiUrl,
      `/api/groups/${encodeURIComponent(publicId)}/checkout/approve-budget-override`,
      { method: "POST", body: { confirmation_id }, auth: true },
    ),

  approveHighValue: (publicId: string, confirmation_id: string) =>
    apiRequest<ApprovalResponseLike>(
      env.commerceApiUrl,
      `/api/groups/${encodeURIComponent(publicId)}/checkout/approve-high-value`,
      { method: "POST", body: { confirmation_id }, auth: true },
    ),

  confirmCheckout: (publicId: string, confirmation_id: string) =>
    apiRequest<OrderDetailResponse>(
      env.commerceApiUrl,
      `/api/groups/${encodeURIComponent(publicId)}/checkout/confirm`,
      { method: "POST", body: { confirmation_id }, auth: true },
    ),

  subscribeEvents: async (
    publicId: string,
    onUpdate: () => void,
    signal: AbortSignal,
  ): Promise<void> => {
    const token = useAuthStore.getState().token;
    const memberTok = getGroupMemberToken(publicId);
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    if (memberTok) headers["X-Group-Member-Token"] = memberTok;

    const resp = await fetch(
      `${env.commerceApiUrl}/api/groups/${encodeURIComponent(publicId)}/events`,
      { headers, credentials: "include", signal },
    );
    if (!resp.ok || !resp.body) return;
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (!signal.aborted) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      if (buffer.includes("event: group.updated")) {
        buffer = "";
        onUpdate();
      }
    }
  },
};
