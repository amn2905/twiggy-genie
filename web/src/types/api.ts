export type DietType = "veg" | "nonveg" | "jain" | "eggetarian";
export type LanguagePreference = "auto" | "en" | "hi" | "hinglish";

export interface ApiErrorDetail {
  code: string;
  message: string;
  request_id?: string | null;
  details?: unknown;
}

export interface PaginationMeta {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
}

export interface PaginatedResponse<T> {
  items: T[];
  pagination: PaginationMeta;
}

export interface ProfileResponse {
  phone: string | null;
  default_address: string | null;
  city: string | null;
  lat: number | null;
  lng: number | null;
  diet: DietType;
  allergens: string[];
  default_budget: number | null;
  preferred_language?: LanguagePreference;
  preference_learning_enabled?: boolean;
  updated_at: string;
}

export interface UserResponse {
  id: string;
  name: string;
  email: string;
  is_active: boolean;
  created_at: string;
  profile: ProfileResponse;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_at: string;
  user: UserResponse;
}

export interface RegisterRequest {
  name: string;
  email: string;
  password: string;
  phone?: string | null;
  city?: string | null;
  delivery_address?: string | null;
  diet: DietType;
  allergens: string[];
  default_budget?: number | null;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface GoogleLoginRequest {
  credential: string;
}

export interface ProfileUpdateRequest {
  name?: string | null;
  phone?: string | null;
  default_address?: string | null;
  city?: string | null;
  lat?: number | null;
  lng?: number | null;
  diet?: DietType | null;
  allergens?: string[] | null;
  default_budget?: number | null;
  preferred_language?: LanguagePreference | null;
}

export interface McpTokenMetadata {
  id: string;
  label: string;
  token_prefix: string;
  scopes: string[];
  expires_at: string;
  revoked_at: string | null;
  last_used_at: string | null;
  created_at: string;
}

export interface McpTokenIssuedResponse {
  token: string;
  metadata: McpTokenMetadata;
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string | null;
  lat: number;
  lng: number;
  rating: number | string;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  estimated_eta_minutes: number | null;
  distance_km: number | null;
  eta_basis: string | null;
}

export interface RestaurantDetail extends RestaurantSummary {
  created_at: string;
  updated_at: string;
  dish_count: number;
}

export interface DishResponse {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg" | null;
  jain_friendly: boolean | null;
  spice_level: number | null;
  allergens: string[] | null;
  price: number;
  prep_minutes: number;
  rating: number | string;
  is_available: boolean;
  is_allergen_data_known: boolean;
  is_diet_data_known: boolean;
}

export interface MenuResponse {
  restaurant: RestaurantSummary;
  items: DishResponse[];
  pagination: PaginationMeta;
}

export interface RestaurantFilters {
  city?: string;
  cuisine?: string;
  search?: string;
  is_open?: boolean;
  price_band?: number;
  min_rating?: number;
  veg_available?: boolean;
  jain_available?: boolean;
  max_dish_price?: number;
  max_eta_minutes?: number;
  diet?: DietType;
  page?: number;
  page_size?: number;
}

export interface CartItemResponse {
  id: string;
  dish_id: string;
  dish_name: string;
  veg_type: string | null;
  jain_friendly: boolean | null;
  allergens: string[] | null;
  is_allergen_data_known: boolean;
  is_diet_data_known: boolean;
  is_available: boolean;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface PriceBreakdown {
  subtotal: number;
  delivery_fee: number;
  service_fee: number;
  total_amount: number;
  currency: string;
}

export interface CartResponse {
  id: string | null;
  status: string;
  restaurant: RestaurantSummary | null;
  items: CartItemResponse[];
  pricing: PriceBreakdown;
  estimated_eta_minutes: number | null;
  eta_basis: string | null;
  saved_default_budget: number | null;
  requires_budget_override: boolean;
  budget_excess_inr: number;
  requires_high_value_confirm: boolean;
  updated_at: string | null;
}

export type OrderStatus =
  | "PLACED"
  | "ACCEPTED"
  | "PREPARING"
  | "OUT_FOR_DELIVERY"
  | "DELIVERED"
  | "CANCELLED";

export interface OrderItemResponse {
  id: string;
  dish_id: string;
  dish_name_snapshot: string;
  veg_type_snapshot: string | null;
  jain_friendly_snapshot: boolean | null;
  allergens_snapshot: string[] | null;
  quantity: number;
  unit_price: number;
  total_price: number;
}

export interface OrderStatusHistoryResponse {
  id: string;
  previous_status: string | null;
  new_status: string;
  actor: string;
  changed_at: string;
  description: string | null;
}

export interface OrderSummaryResponse {
  id: string;
  order_number: string;
  restaurant_id: string;
  restaurant_name: string;
  status: OrderStatus;
  subtotal: number;
  delivery_fee: number;
  service_fee: number;
  total_amount: number;
  delivery_address: string;
  eta_minutes: number | null;
  estimated_delivery_time: string | null;
  budget_override_used: boolean;
  high_value_confirmed: boolean;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  created_at: string;
  updated_at: string;
  status_updated_at: string;
}

export interface OrderDetailResponse extends OrderSummaryResponse {
  items: OrderItemResponse[];
  status_history: OrderStatusHistoryResponse[];
}

export interface GenieHealthResponse {
  status: string;
  service: string;
  version: string;
  llm_provider: string;
  llm_model: string;
  llm_configured: boolean;
  stt_configured?: boolean;
}

export type ResponseType =
  | "text"
  | "restaurant_list"
  | "menu"
  | "dish_detail"
  | "cart_summary"
  | "order_preview"
  | "order_placed"
  | "order_tracking"
  | "order_cancelled"
  | "clarification"
  | "error";

export interface StructuredRestaurant {
  id: string;
  name: string;
  cuisine: string;
  city?: string | null;
  rating?: number | null;
  is_open?: boolean | null;
  price_band?: number | null;
  estimated_eta_minutes?: number | null;
  description?: string | null;
}

export interface StructuredDish {
  id: string;
  restaurant_id?: string | null;
  restaurant_name?: string | null;
  name: string;
  price_inr?: number | null;
  veg_type?: "veg" | "egg" | "nonveg" | null;
  jain_friendly?: boolean | null;
  spice_level?: number | null;
  allergens?: string[] | null;
  prep_minutes?: number | null;
  rating?: number | null;
  is_available?: boolean | null;
  ingredients?: string[] | null;
}

export interface StructuredCartItem {
  cart_item_id: string;
  dish_id: string;
  dish_name: string;
  quantity: number;
  unit_price_inr: number;
  line_total_inr: number;
  veg_type?: "veg" | "egg" | "nonveg" | null;
  jain_friendly?: boolean | null;
  allergens?: string[] | null;
  is_available?: boolean | null;
}

export interface StructuredCart {
  restaurant_id?: string | null;
  restaurant_name?: string | null;
  items: StructuredCartItem[];
  subtotal_inr: number;
  delivery_fee_inr: number;
  service_fee_inr: number;
  final_total_inr: number;
  estimated_eta_minutes?: number | null;
  saved_default_budget_inr?: number | null;
  requires_budget_override?: boolean;
  requires_high_value_confirm?: boolean;
}

export interface StructuredOrder {
  order_id?: string | null;
  order_number?: string | null;
  restaurant_name?: string | null;
  status?: string | null;
  total_inr?: number | null;
  eta_minutes?: number | null;
  delivery_address?: string | null;
}

export interface SuggestedAction {
  label: string;
  action_type:
    | "add_to_cart"
    | "navigate_restaurant"
    | "navigate_order"
    | "preview_order"
    | "send_message";
  payload: Record<string, unknown>;
}

export interface StructuredResponseData {
  restaurants?: StructuredRestaurant[];
  restaurant?: StructuredRestaurant | null;
  dishes?: StructuredDish[];
  dish?: StructuredDish | null;
  similar_dishes?: StructuredDish[];
  cart?: StructuredCart | null;
  order?: StructuredOrder | null;
  total_matches?: number;
  total_dishes?: number;
}

export interface ConversationSummary {
  id: string;
  title: string;
  status: string;
  state: string;
  created_at: string;
  updated_at: string;
}

export interface MessageItem {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  message_metadata: Record<string, unknown>;
  created_at: string;
}

export interface ToolEventItem {
  id: string;
  tool_name: string;
  input_summary: Record<string, unknown>;
  output_summary: Record<string, unknown>;
  execution_status: "started" | "success" | "failed" | "blocked";
  execution_time_ms: number;
  created_at: string;
}

export interface PreviewSummaryPayload {
  restaurant_id?: string;
  restaurant_name?: string;
  items?: Array<{
    dish_id?: string;
    dish_name?: string;
    quantity?: number;
    unit_price_inr?: number;
    line_total_inr?: number;
    veg_type?: string | null;
    jain_friendly?: boolean | null;
    allergens?: string[] | null;
  }>;
  subtotal_inr?: number;
  delivery_fee_inr?: number;
  service_fee_inr?: number;
  final_total_inr?: number;
  eta_minutes?: number;
  eta_basis?: string;
  delivery_address?: string;
  dietary_validation?: { passed?: boolean; status?: string; details?: string };
  allergen_validation?: { passed?: boolean; status?: string; details?: string };
  saved_default_budget_inr?: number | null;
  budget_excess_inr?: number;
  requires_budget_override?: boolean;
  budget_override_approved?: boolean;
  requires_high_value_confirm?: boolean;
  high_value_approved?: boolean;
  high_value_threshold_inr?: number;
  confirmation_reference?: string;
  expires_at?: string;
}

export interface PendingActionSummary {
  confirmation_reference: string;
  approval_state: string;
  preview_summary: PreviewSummaryPayload;
  expires_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  context_json: Record<string, unknown>;
  messages: MessageItem[];
  tool_events: ToolEventItem[];
  pending_action: PendingActionSummary | null;
}

export interface ChatStreamRequest {
  conversation_id?: string | null;
  message: string;
  client_request_id?: string;
  language_preference?: LanguagePreference | null;
  input_mode?: "text" | "voice";
  stt_confidence?: number | null;
  original_transcript?: string | null;
}

export type GroupStatus =
  | "OPEN"
  | "LOCKED"
  | "CHECKOUT_PENDING"
  | "PLACED"
  | "CANCELLED"
  | "EXPIRED";

export interface GroupInviteMetadata {
  id: string;
  expires_at: string;
  revoked_at: string | null;
  usage_limit: number;
  usage_count: number;
  created_at: string;
}

export interface GroupMemberItem {
  id: string;
  member_id: string;
  dish_id: string;
  dish_name: string;
  veg_type: string | null;
  jain_friendly: boolean | null;
  allergens: string[] | null;
  quantity: number;
  unit_price: number;
  line_total: number;
  is_available: boolean;
}

export interface GroupMemberSummary {
  id: string;
  display_name: string;
  role: "HOST" | "MEMBER" | "GUEST";
  diet: DietType;
  allergens: string[];
  is_current_actor: boolean;
  joined_at: string;
  items: GroupMemberItem[];
  subtotal: number;
}

export interface GroupPricingBreakdown {
  subtotal: number;
  delivery_fee: number;
  service_fee: number;
  total_amount: number;
  currency: string;
  group_budget_limit: number | null;
  host_default_budget: number | null;
  budget_exceeded: boolean;
  budget_excess_inr: number;
  requires_high_value_confirm: boolean;
}

export interface GroupOrderDetail {
  id: string;
  public_id: string;
  title: string;
  status: GroupStatus;
  restaurant: RestaurantSummary;
  participant_limit: number;
  ordering_deadline: string | null;
  invite_expires_at: string | null;
  locked_at: string | null;
  placed_order_id: string | null;
  placed_order_number: string | null;
  is_host: boolean;
  current_member_id: string | null;
  members: GroupMemberSummary[];
  pricing: GroupPricingBreakdown;
  invites: GroupInviteMetadata[];
  created_at: string;
  updated_at: string;
}

export interface GroupSummaryListItem {
  id: string;
  public_id: string;
  title: string;
  status: GroupStatus;
  restaurant_id: string;
  restaurant_name: string;
  member_count: number;
  participant_limit: number;
  subtotal: number;
  is_host: boolean;
  ordering_deadline: string | null;
  placed_order_id: string | null;
  updated_at: string;
}

export interface GroupInvitePreview {
  public_id: string;
  title: string;
  status: GroupStatus;
  restaurant: RestaurantSummary;
  participant_count: number;
  participant_limit: number;
  ordering_deadline: string | null;
  invite_expires_at: string;
}

export interface GroupCheckoutPreview {
  confirmation_id: string;
  expires_at: string;
  restaurant_id: string;
  restaurant_name: string;
  items: Array<{
    dish_id: string;
    dish_name: string;
    quantity: number;
    unit_price: number;
    line_total: number;
  }>;
  subtotal: number;
  delivery_fee: number;
  service_fee: number;
  final_total: number;
  delivery_address: string;
  eta_minutes: number;
  saved_default_budget: number | null;
  budget_excess_inr: number;
  requires_budget_override: boolean;
  budget_override_approved: boolean;
  requires_high_value_confirm: boolean;
  high_value_approved: boolean;
  high_value_threshold_inr: number;
}

export interface ContextualWeather {
  available: boolean;
  condition: "rain" | "hot" | "cold" | "cloudy" | "comfortable" | "unknown";
  temperature_c: number | null;
  precipitation_mm: number | null;
  cloud_cover_pct: number | null;
  observed_at: string | null;
  source: "open_meteo_live" | "open_meteo_cache" | "stale_cache" | "unavailable";
  is_stale: boolean;
  attribution: string | null;
  reason: string | null;
}

export interface SuggestedDish {
  dish_id: string;
  dish_name: string;
  restaurant_id: string;
  restaurant_name: string;
  cuisine: string;
  price_inr: number;
  rating: number;
  veg_type: string | null;
  jain_friendly: boolean | null;
  spice_level: number | null;
  allergens: string[] | null;
  is_available: boolean;
  eta_minutes: number;
  reason: string;
}

export interface ApprovalResponseLike {
  confirmation_status: string;
  approval_type: string;
  approved: boolean;
  ready_to_place: boolean;
}

export interface ContextualSuggestionsResponse {
  city: string | null;
  local_time: string;
  timezone: string;
  meal_period: "breakfast" | "lunch" | "evening_snacks" | "dinner" | "late_night";
  meal_label: string;
  weather: ContextualWeather;
  applied_diet: DietType;
  applied_budget_inr: number | null;
  restaurants: RestaurantSummary[];
  dishes: SuggestedDish[];
  note: string;
}

export type PreferenceCategory =
  | "preferred_cuisine"
  | "frequent_dish"
  | "preferred_restaurant"
  | "typical_spending"
  | "preferred_portion"
  | "preferred_spice"
  | "preferred_time"
  | "explicit_preference"
  | "disliked_item"
  | "avoided_restaurant";

export type PreferenceSource = "explicit" | "order_history" | "inferred";

export interface UserPreferenceItem {
  id: string;
  category: PreferenceCategory;
  value: Record<string, unknown>;
  source: PreferenceSource;
  confidence: number;
  evidence_count: number;
  evidence_summary: string | null;
  is_active: boolean;
  expires_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PreferenceListResponse {
  learning_enabled: boolean;
  preferences: UserPreferenceItem[];
  total: number;
  note: string;
}

export interface PreferenceSyncResponse {
  learning_enabled: boolean;
  analyzed_completed_orders: number;
  created_or_updated: number;
  skipped_explicit_overrides: number;
  preferences: UserPreferenceItem[];
}

export interface PreferenceClearResponse {
  scope: "learned" | "all";
  deleted_count: number;
  remaining_count: number;
}
