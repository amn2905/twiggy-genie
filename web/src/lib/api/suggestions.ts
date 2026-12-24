import { env } from "@/lib/env";
import { apiRequest } from "@/lib/api/client";
import type { ContextualSuggestionsResponse } from "@/types/api";

export const suggestionsApi = {
  get: (limit = 6) =>
    apiRequest<ContextualSuggestionsResponse>(
      env.genieAgentUrl,
      `/api/genie/suggestions?limit=${encodeURIComponent(String(limit))}`,
      { method: "GET", auth: true },
    ),
};
