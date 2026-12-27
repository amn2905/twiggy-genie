import { env } from "@/lib/env";
import { apiRequest } from "./client";
import type {
  PreferenceCategory,
  PreferenceClearResponse,
  PreferenceListResponse,
  PreferenceSyncResponse,
  UserPreferenceItem,
} from "@/types/api";

export const preferencesApi = {
  list: (includeInactive = false) =>
    apiRequest<PreferenceListResponse>(
      env.commerceApiUrl,
      `/api/preferences${includeInactive ? "?include_inactive=true" : ""}`,
      { method: "GET", auth: true },
    ),

  create: (payload: { category: PreferenceCategory; value: Record<string, unknown>; is_active?: boolean }) =>
    apiRequest<UserPreferenceItem>(env.commerceApiUrl, "/api/preferences", {
      method: "POST",
      body: payload,
      auth: true,
    }),

  update: (preferenceId: string, payload: { value?: Record<string, unknown>; is_active?: boolean }) =>
    apiRequest<UserPreferenceItem>(env.commerceApiUrl, `/api/preferences/${encodeURIComponent(preferenceId)}`, {
      method: "PATCH",
      body: payload,
      auth: true,
    }),

  remove: (preferenceId: string) =>
    apiRequest<void>(env.commerceApiUrl, `/api/preferences/${encodeURIComponent(preferenceId)}`, {
      method: "DELETE",
      auth: true,
    }),

  clear: (scope: "learned" | "all" = "learned") =>
    apiRequest<PreferenceClearResponse>(env.commerceApiUrl, `/api/preferences?scope=${scope}`, {
      method: "DELETE",
      auth: true,
    }),

  sync: () =>
    apiRequest<PreferenceSyncResponse>(env.commerceApiUrl, "/api/preferences/sync", {
      method: "POST",
      auth: true,
    }),

  updateSettings: (learningEnabled: boolean) =>
    apiRequest<{ learning_enabled: boolean }>(env.commerceApiUrl, "/api/preferences/settings", {
      method: "PATCH",
      body: { learning_enabled: learningEnabled },
      auth: true,
    }),
};
