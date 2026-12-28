/**
 * Public frontend runtime configuration.
 * Only VITE_* public URLs are allowed — never expose secrets, API keys, or MCP URLs here.
 */
export const env = {
  commerceApiUrl: (
    import.meta.env.VITE_COMMERCE_API_URL || "http://localhost:8000"
  ).replace(/\/+$/, ""),
  genieAgentUrl: (
    import.meta.env.VITE_GENIE_AGENT_URL || "http://localhost:8002"
  ).replace(/\/+$/, ""),
  sttEndpoint: (import.meta.env.VITE_STT_ENDPOINT || "").trim(),
  googleClientId: (import.meta.env.VITE_GOOGLE_CLIENT_ID || "").trim(),
} as const;
