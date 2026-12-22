import { env } from "@/lib/env";
import { apiRequest } from "./client";
import type { ProfileUpdateRequest, UserResponse } from "@/types/api";

export const profileApi = {
  get: () =>
    apiRequest<UserResponse>(env.commerceApiUrl, "/api/profile", {
      method: "GET",
      auth: true,
    }),

  update: (payload: ProfileUpdateRequest) =>
    apiRequest<UserResponse>(env.commerceApiUrl, "/api/profile", {
      method: "PATCH",
      body: payload,
      auth: true,
    }),
};
