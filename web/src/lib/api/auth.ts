import { env } from "@/lib/env";
import { apiRequest } from "./client";
import type {
  AuthTokenResponse,
  GoogleLoginRequest,
  LoginRequest,
  McpTokenIssuedResponse,
  McpTokenMetadata,
  RegisterRequest,
  UserResponse,
} from "@/types/api";

export const authApi = {
  register: (payload: RegisterRequest) =>
    apiRequest<AuthTokenResponse>(env.commerceApiUrl, "/api/auth/register", {
      method: "POST",
      body: payload,
      auth: false,
    }),

  login: (payload: LoginRequest) =>
    apiRequest<AuthTokenResponse>(env.commerceApiUrl, "/api/auth/login", {
      method: "POST",
      body: payload,
      auth: false,
    }),

  googleLogin: (payload: GoogleLoginRequest) =>
    apiRequest<AuthTokenResponse>(env.commerceApiUrl, "/api/auth/google", {
      method: "POST",
      body: payload,
      auth: false,
    }),

  logout: () =>
    apiRequest<{ status: string; revoked_at: string }>(env.commerceApiUrl, "/api/auth/logout", {
      method: "POST",
      auth: true,
    }),

  me: () =>
    apiRequest<UserResponse>(env.commerceApiUrl, "/api/auth/me", {
      method: "GET",
      auth: true,
    }),

  listMcpTokens: () =>
    apiRequest<McpTokenMetadata[]>(env.commerceApiUrl, "/api/auth/mcp-tokens", {
      method: "GET",
      auth: true,
    }),

  createMcpToken: (payload: { label: string; expires_in_days?: number; scopes?: Array<"mcp:read" | "mcp:order"> }) =>
    apiRequest<McpTokenIssuedResponse>(env.commerceApiUrl, "/api/auth/mcp-tokens", {
      method: "POST",
      body: payload,
      auth: true,
    }),

  revokeMcpToken: (tokenId: string) =>
    apiRequest<McpTokenMetadata>(env.commerceApiUrl, `/api/auth/mcp-tokens/${encodeURIComponent(tokenId)}`, {
      method: "DELETE",
      auth: true,
    }),
};
