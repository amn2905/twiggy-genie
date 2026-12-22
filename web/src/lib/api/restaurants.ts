import { env } from "@/lib/env";
import { apiRequest } from "./client";
import type {
  CartResponse,
  DietType,
  MenuResponse,
  PaginatedResponse,
  RestaurantDetail,
  RestaurantFilters,
  RestaurantSummary,
} from "@/types/api";

function buildQuery(params: Record<string, string | number | boolean | undefined>): string {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== "" && v !== null) {
      qs.set(k, String(v));
    }
  });
  const encoded = qs.toString();
  return encoded ? `?${encoded}` : "";
}

export const restaurantsApi = {
  list: (filters: RestaurantFilters = {}) => {
    const query = buildQuery({
      city: filters.city,
      cuisine: filters.cuisine,
      search: filters.search,
      is_open: filters.is_open,
      price_band: filters.price_band,
      min_rating: filters.min_rating,
      veg_available: filters.veg_available,
      jain_available: filters.jain_available,
      max_dish_price: filters.max_dish_price,
      max_eta_minutes: filters.max_eta_minutes,
      diet: filters.diet,
      page: filters.page ?? 1,
      page_size: filters.page_size ?? 12,
    });
    return apiRequest<PaginatedResponse<RestaurantSummary>>(
      env.commerceApiUrl,
      `/api/restaurants${query}`,
      { auth: true },
    );
  },

  getById: (restaurantId: string) =>
    apiRequest<RestaurantDetail>(
      env.commerceApiUrl,
      `/api/restaurants/${encodeURIComponent(restaurantId)}`,
      { auth: true },
    ),

  getMenu: (
    restaurantId: string,
    opts: {
      veg_type?: "veg" | "egg" | "nonveg";
      jain_friendly?: boolean;
      diet?: DietType;
      max_price?: number;
      min_spice?: number;
      max_spice?: number;
      exclude_allergens?: string[];
      page?: number;
      page_size?: number;
    } = {},
  ) => {
    const query = buildQuery({
      veg_type: opts.veg_type,
      jain_friendly: opts.jain_friendly,
      diet: opts.diet,
      max_price: opts.max_price,
      min_spice: opts.min_spice,
      max_spice: opts.max_spice,
      exclude_allergens:
        opts.exclude_allergens && opts.exclude_allergens.length > 0
          ? opts.exclude_allergens.join(",")
          : undefined,
      page: opts.page ?? 1,
      page_size: opts.page_size ?? 50,
    });
    return apiRequest<MenuResponse>(
      env.commerceApiUrl,
      `/api/restaurants/${encodeURIComponent(restaurantId)}/menu${query}`,
      { auth: true },
    );
  },
};

export const cartApi = {
  get: () =>
    apiRequest<CartResponse>(env.commerceApiUrl, "/api/cart", {
      method: "GET",
      auth: true,
    }),

  addItem: (dish_id: string, quantity = 1) =>
    apiRequest<CartResponse>(env.commerceApiUrl, "/api/cart/items", {
      method: "POST",
      body: { dish_id, quantity },
      auth: true,
    }),

  updateItem: (itemId: string, quantity: number) =>
    apiRequest<CartResponse>(
      env.commerceApiUrl,
      `/api/cart/items/${encodeURIComponent(itemId)}`,
      {
        method: "PATCH",
        body: { quantity },
        auth: true,
      },
    ),

  removeItem: (itemId: string) =>
    apiRequest<CartResponse>(
      env.commerceApiUrl,
      `/api/cart/items/${encodeURIComponent(itemId)}`,
      {
        method: "DELETE",
        auth: true,
      },
    ),

  clear: () =>
    apiRequest<CartResponse>(env.commerceApiUrl, "/api/cart", {
      method: "DELETE",
      auth: true,
    }),
};
