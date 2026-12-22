import { env } from "@/lib/env";
import { apiRequest } from "./client";
import type { OrderDetailResponse, OrderSummaryResponse } from "@/types/api";

export const ordersApi = {
  list: () =>
    apiRequest<OrderSummaryResponse[]>(env.commerceApiUrl, "/api/orders", {
      method: "GET",
      auth: true,
    }),

  getById: (orderId: string) =>
    apiRequest<OrderDetailResponse>(
      env.commerceApiUrl,
      `/api/orders/${encodeURIComponent(orderId)}`,
      {
        method: "GET",
        auth: true,
      },
    ),

  cancel: (orderId: string, reason?: string) =>
    apiRequest<OrderDetailResponse>(
      env.commerceApiUrl,
      `/api/orders/${encodeURIComponent(orderId)}/cancel`,
      {
        method: "POST",
        body: reason ? { reason } : {},
        auth: true,
      },
    ),
};

export const CANCELLABLE_ORDER_STATUSES = new Set(["PLACED", "ACCEPTED", "PREPARING"]);
