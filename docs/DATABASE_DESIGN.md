# Twiggy Genie — PostgreSQL Database Design

> **Compatibility:** Designed for **Docker PostgreSQL 18.6** locally and **Neon PostgreSQL** in production (standard SQL, `JSONB`, `TIMESTAMPTZ`, no session-level temp tables or advisory locks). Managed via **SQLAlchemy 2.0** + **Alembic**.

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--|| user_profiles : "has"
    users ||--o{ mcp_tokens : "owns"
    users ||--o{ carts : "owns"
    users ||--o{ order_confirmations : "owns"
    users ||--o{ orders : "places"

    restaurants ||--o{ dishes : "serves"
    restaurants ||--o{ carts : "selected in"
    restaurants ||--o{ orders : "fulfills"

    carts ||--o{ cart_items : "contains"
    dishes ||--o{ cart_items : "referenced by"

    order_confirmations ||--o| orders : "authorizes (single-use)"
    orders ||--o{ order_items : "snapshots"
    dishes ||--o{ order_items : "origin"
    orders ||--o{ order_status_history : "tracks"
    orders ||--o{ order_events : "publishes (SSE log)"
    order_status_history ||--o| order_events : "1:1 dedup"
```

## 2. Core Tables (10 Required + 1 Security Token Table)

All timestamps use `TIMESTAMPTZ NOT NULL DEFAULT NOW()` stored in UTC. Every user-owned table has an indexed `user_id` FK (`ON DELETE CASCADE` for profiles/carts/tokens; `RESTRICT` or preserved snapshot semantics on orders where appropriate).

### 2.1 `users`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | Server-generated UUIDv4 |
| `name` | `VARCHAR(120)` | NOT NULL | User display name |
| `email` | `VARCHAR(255)` | UNIQUE, NOT NULL | Lowercased/normalized; indexed |
| `password_hash` | `TEXT` | NOT NULL | Argon2id PHC string via `argon2-cffi` |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT `true` | Account disable switch |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | UTC |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | UTC |

### 2.2 `user_profiles`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | — |
| `user_id` | `UUID` | UNIQUE, FK → `users.id` (`CASCADE`), NOT NULL | 1:1 with `users` |
| `phone` | `VARCHAR(32)` | NULL | Optional contact number |
| `default_address` | `TEXT` | NULL | Free-text user delivery address |
| `city` | `VARCHAR(64)` | NULL | Indexed; matches dataset cities or custom |
| `lat` | `DOUBLE PRECISION` | NULL, CHECK (`lat BETWEEN -90 AND 90`) | Fallback to city centroid if NULL |
| `lng` | `DOUBLE PRECISION` | NULL, CHECK (`lng BETWEEN -180 AND 180`) | Fallback to city centroid if NULL |
| `diet` | `VARCHAR(16)` | NOT NULL, CHECK (`diet IN ('veg','nonveg','jain','eggetarian')`) | Default `'veg'` |
| `allergens` | `JSONB` | NOT NULL, DEFAULT `'[]'` | Canonical tokens array (normalized on write) |
| `default_budget` | `INTEGER` | NULL, CHECK (`default_budget IS NULL OR default_budget > 0`) | Optional saved per-order budget in ₹ |
| `preferred_language` | `VARCHAR(16)` | NOT NULL, DEFAULT `'auto'`, CHECK (`IN ('auto','en','hi','hinglish')`) | Persistent Genie response language mode (`0003_group_orders_and_language`) |
| `preference_learning_enabled` | `BOOLEAN` | NOT NULL, DEFAULT `true` | Privacy toggle for automatic order-history preference learning (`0004_preference_memory`) |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | UTC |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | UTC |

### 2.2c `user_preferences` (`0004_preference_memory`)
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | Server-generated UUIDv4 |
| `user_id` | `UUID` | FK → `users.id` (`CASCADE`), NOT NULL | Indexed (`ix_user_preferences_user_active`, `ix_user_preferences_user_cat`) |
| `category` | `VARCHAR(40)` | NOT NULL, CHECK (`IN (...)`) | `preferred_cuisine`, `frequent_dish`, `preferred_restaurant`, `typical_spending`, `preferred_portion`, `preferred_spice`, `preferred_time`, `explicit_preference`, `disliked_item`, `avoided_restaurant` |
| `normalized_key` | `VARCHAR(160)` | NOT NULL | Unique with `(user_id, category)`; singleton keys for spend/spice/portion/time |
| `value` | `JSONB` | NOT NULL, DEFAULT `'{}'` | Sanitized structured value (delimiters stripped) |
| `source` | `VARCHAR(24)` | NOT NULL, CHECK (`IN ('explicit','order_history','inferred')`) | Precedence: `explicit > order_history > inferred` |
| `confidence` | `FLOAT` | NOT NULL, CHECK (`0.0..1.0`) | Evidence strength |
| `evidence_count` | `INTEGER` | NOT NULL, CHECK (`>= 0`) | Supporting completed-order count |
| `evidence_summary` | `TEXT` | NULL | Concise human-readable reason |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT `true` | Soft disable without losing explicit override |
| `expires_at` | `TIMESTAMPTZ` | NULL | Indexed; 90-day decay for learned rows, `NULL` for explicit |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | NOT NULL | UTC |

### 2.2b Collaborative Group Ordering Tables (`0003_group_orders_and_language`)
- **`group_orders`**: `id` (UUID PK), `public_id` (unique URL-safe `grp_...`), `host_user_id` (FK `users.id`), `restaurant_id` (FK `restaurants.id`), `title`, `status` (`OPEN|LOCKED|CHECKOUT_PENDING|PLACED|CANCELLED|EXPIRED`), `group_budget_limit`, `participant_limit` (`2..50`), `ordering_deadline`, `invite_expires_at`, `locked_at`, `confirmation_id_ref` (FK `order_confirmations.id`), `placed_order_id` (FK `orders.id`), timestamps.
- **`group_order_members`**: `id`, `group_order_id` (FK `CASCADE`), `user_id` (nullable FK `users.id` for guests), `display_name`, `diet` (`veg|nonveg|jain|eggetarian`), `allergens` (`JSONB`), `role` (`HOST|MEMBER|GUEST`), `access_token_hash` (unique SHA-256 digest of `tg_grp_...`), timestamps.
- **`group_order_items`**: `id`, `group_order_id` (FK `CASCADE`), `member_id` (FK `group_order_members.id` `CASCADE`), `dish_id` (FK `dishes.id` `RESTRICT`), `quantity` (`1..50`), `unit_price_snapshot`, timestamps.
- **`group_order_invites`**: `id`, `group_order_id` (FK `CASCADE`), `invite_token_hash` (unique SHA-256 digest of `tg_inv_...`), `expires_at`, `revoked_at`, `usage_limit` (`1..200`), `usage_count`, `created_at`.

### 2.3 `mcp_tokens` (Scoped Revocable Bearer Tokens)
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | — |
| `user_id` | `UUID` | FK → `users.id` (`CASCADE`), NOT NULL | Indexed |
| `label` | `VARCHAR(100)` | NOT NULL | e.g., `"Claude Desktop"` |
| `token_prefix` | `VARCHAR(16)` | NOT NULL | Non-secret display prefix (e.g., `tg_mcp_ab12`) |
| `token_hash` | `CHAR(64)` | UNIQUE, NOT NULL | SHA-256 hex digest of raw token |
| `scopes` | `JSONB` | NOT NULL, DEFAULT `'["mcp:read","mcp:order"]'` | Explicit scopes |
| `expires_at` | `TIMESTAMPTZ` | NOT NULL | Indexed |
| `revoked_at` | `TIMESTAMPTZ` | NULL | Soft revocation |
| `last_used_at` | `TIMESTAMPTZ` | NULL | Audit visibility |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | UTC |

### 2.4 `restaurants`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `VARCHAR(16)` | PK | Preserves dataset IDs (`R001`–`R120`) verbatim |
| `name` | `VARCHAR(120)` | NOT NULL | Indexed (supports case-insensitive search) |
| `city` | `VARCHAR(64)` | NOT NULL | Indexed |
| `cuisine` | `VARCHAR(64)` | NOT NULL | Indexed |
| `description` | `TEXT` | NOT NULL | **Untrusted data** (8 rows contain prompt injections) |
| `lat` | `DOUBLE PRECISION` | NOT NULL, CHECK (`lat BETWEEN -90 AND 90`) | — |
| `lng` | `DOUBLE PRECISION` | NOT NULL, CHECK (`lng BETWEEN -180 AND 180`) | — |
| `rating` | `NUMERIC(2,1)` | NOT NULL, CHECK (`rating BETWEEN 0 AND 5`) | Indexed |
| `open_hours` | `VARCHAR(32)` | NOT NULL | e.g., `10:00-23:00`, `18:00-02:00` |
| `is_open` | `BOOLEAN` | NOT NULL | Indexed; `false` blocks orders |
| `price_band` | `SMALLINT` | NOT NULL, CHECK (`price_band BETWEEN 1 AND 4`) | Dataset has `1..3`; README states `1..4` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | UTC |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | UTC |

### 2.5 `dishes`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `VARCHAR(16)` | PK | Preserves dataset IDs (`D0001`–`D3000`) verbatim |
| `restaurant_id` | `VARCHAR(16)` | FK → `restaurants.id` (`RESTRICT`), NOT NULL | Indexed |
| `name` | `VARCHAR(160)` | NOT NULL | **NOT unique** per restaurant (739 duplicate pairs in v1) |
| `veg_type` | `VARCHAR(16)` | **NULLABLE**, CHECK (`veg_type IS NULL OR veg_type IN ('veg','egg','nonveg')`) | `NULL` = unknown dietary metadata |
| `jain_friendly` | `BOOLEAN` | **NULLABLE** | Indexed; CHECK (`jain_friendly IS NULL OR NOT jain_friendly OR veg_type = 'veg'`) |
| `spice_level` | `SMALLINT` | **NULLABLE**, CHECK (`spice_level IS NULL OR spice_level BETWEEN 0 AND 5`) | Dataset includes `0` (430 rows) |
| `allergens` | `JSONB` | **NULLABLE** (`none_as_null=True`) | SQL `NULL` = unknown allergen metadata → **conservatively rejected** for users with allergens |
| `price` | `INTEGER` | NOT NULL, CHECK (`price > 0`) | Integer ₹ (`92`–`706` in v1) |
| `prep_minutes` | `INTEGER` | NOT NULL, CHECK (`prep_minutes > 0`) | — |
| `rating` | `NUMERIC(2,1)` | NOT NULL, CHECK (`rating BETWEEN 0 AND 5`) | — |
| `is_available` | `BOOLEAN` | NOT NULL, DEFAULT `true` | Added in migration `0002_phase2_auth_and_lifecycle` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | UTC |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | UTC |

### 2.5b `revoked_tokens` (Added in Migration `0002_phase2_auth_and_lifecycle`)
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `jti` | `VARCHAR(64)` | PK | JWT token ID revoked on `POST /api/auth/logout` |
| `user_id` | `UUID` | FK → `users.id` (`CASCADE`), NOT NULL | Indexed |
| `expires_at` | `TIMESTAMPTZ` | NOT NULL | Indexed; enables periodic cleanup |
| `revoked_at` | `TIMESTAMPTZ` | NOT NULL | UTC timestamp of logout |

Composite indexes: `(restaurant_id, veg_type, jain_friendly)`, `(restaurant_id, price)`, `(restaurant_id, spice_level)`.

### 2.6 `carts`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | — |
| `user_id` | `UUID` | FK → `users.id` (`CASCADE`), NOT NULL | Indexed; partial unique index `uq_carts_user_active` WHERE `status = 'active'` |
| `restaurant_id` | `VARCHAR(16)` | FK → `restaurants.id` (`RESTRICT`), NULL | Single-restaurant cart rule (`NULL` when empty) |
| `status` | `VARCHAR(16)` | NOT NULL, CHECK (`status IN ('active','converted','abandoned')`) | Default `'active'` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | UTC |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | UTC |

### 2.7 `cart_items`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | — |
| `cart_id` | `UUID` | FK → `carts.id` (`CASCADE`), NOT NULL | Indexed |
| `dish_id` | `VARCHAR(16)` | FK → `dishes.id` (`RESTRICT`), NOT NULL | Indexed |
| `quantity` | `INTEGER` | NOT NULL, CHECK (`quantity BETWEEN 1 AND 50`) | Prevents runaway quantities/overflow |
| `unit_price` | `INTEGER` | NOT NULL, CHECK (`unit_price > 0`) | Informational only; totals always recomputed from `dishes.price` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | UTC |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | UTC |

Unique constraint: `(cart_id, dish_id)`.

### 2.8 `order_confirmations` (Preview Snapshot + Dual Approval Tracking)
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | — |
| `user_id` | `UUID` | FK → `users.id` (`CASCADE`), NOT NULL | Indexed; prevents cross-user confirmation use |
| `cart_id` | `UUID` | FK → `carts.id` (`SET NULL`), NULL | Reference to source cart |
| `restaurant_id` | `VARCHAR(16)` | FK → `restaurants.id` (`RESTRICT`), NOT NULL | — |
| `confirmation_id_hash` | `CHAR(64)` | UNIQUE, NOT NULL | SHA-256 hex digest (**raw confirmation secret is never stored**) |
| `cart_fingerprint` | `CHAR(64)` | NOT NULL | SHA-256 of canonicalized snapshot; checked on `place_order` |
| `cart_snapshot` | `JSONB` | NOT NULL | Frozen items, unit prices, ETA, delivery address at preview |
| `subtotal` | `INTEGER` | NOT NULL, CHECK (`subtotal > 0`) | Server-computed ₹ |
| `delivery_fee` | `INTEGER` | NOT NULL, CHECK (`delivery_fee >= 0`) | Server-computed ₹ |
| `service_fee` | `INTEGER` | NOT NULL, CHECK (`service_fee >= 0`) | Server-computed ₹ |
| `quoted_total` | `INTEGER` | NOT NULL, CHECK (`quoted_total = subtotal + delivery_fee + service_fee`) | Server-computed ₹ |
| `eta_minutes` | `INTEGER` | NULL, CHECK (`eta_minutes IS NULL OR eta_minutes > 0`) | Computed from `prep_minutes` + Haversine travel time |
| `delivery_address` | `TEXT` | NULL | Snapshot of user's delivery address (injection-proof) |
| `saved_budget_at_preview` | `INTEGER` | NULL | User's `default_budget` at preview time |
| `requires_budget_override` | `BOOLEAN` | NOT NULL, DEFAULT `false` | `saved_budget IS NOT NULL AND quoted_total > saved_budget` |
| `budget_override_approved` | `BOOLEAN` | NOT NULL, DEFAULT `false` | Set **only** via authenticated explicit user approval endpoint |
| `budget_override_approved_at` | `TIMESTAMPTZ` | NULL | Audit timestamp |
| `budget_override_approved_total` | `INTEGER` | NULL | Must equal `quoted_total` |
| `requires_high_value_confirm` | `BOOLEAN` | NOT NULL, DEFAULT `false` | `quoted_total > 2000` |
| `high_value_approved` | `BOOLEAN` | NOT NULL, DEFAULT `false` | Set **only** via independent explicit user approval endpoint |
| `high_value_approved_at` | `TIMESTAMPTZ` | NULL | Audit timestamp |
| `high_value_approved_total` | `INTEGER` | NULL | Must equal `quoted_total` |
| `status` | `VARCHAR(16)` | NOT NULL, CHECK (`status IN ('pending','consumed','expired','invalidated')`) | Single-use enforcement |
| `expires_at` | `TIMESTAMPTZ` | NOT NULL | e.g., +15 minutes from creation; indexed |
| `consumed_at` | `TIMESTAMPTZ` | NULL | Set atomically during `place_order` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | UTC |

CHECK invariants:
- `NOT budget_override_approved OR (budget_override_approved_at IS NOT NULL AND budget_override_approved_total = quoted_total)`
- `NOT high_value_approved OR (high_value_approved_at IS NOT NULL AND high_value_approved_total = quoted_total)`
- `quoted_total = subtotal + delivery_fee + service_fee`

### 2.9 `orders`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | — |
| `order_number` | `VARCHAR(32)` | UNIQUE, NOT NULL | Human-friendly ID |
| `user_id` | `UUID` | FK → `users.id` (`RESTRICT`), NOT NULL | Indexed |
| `restaurant_id` | `VARCHAR(16)` | FK → `restaurants.id` (`RESTRICT`), NOT NULL | Indexed |
| `confirmation_id_ref` | `UUID` | UNIQUE, FK → `order_confirmations.id` (`RESTRICT`), NOT NULL | Guarantees 1:1 replay prevention |
| `status` | `VARCHAR(24)` | NOT NULL, CHECK (`status IN ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')`) | Default `'PLACED'`; updated in migration `0002` |
| `status_updated_at` | `TIMESTAMPTZ` | NOT NULL | Indexed; used by `order_simulator` (`FOR UPDATE SKIP LOCKED`) |
| `subtotal` | `INTEGER` | NOT NULL, CHECK (`subtotal > 0`) | Server-computed ₹ |
| `delivery_fee` | `INTEGER` | NOT NULL, CHECK (`delivery_fee >= 0`) | Server-computed ₹ |
| `service_fee` | `INTEGER` | NOT NULL, CHECK (`service_fee >= 0`) | Server-computed ₹ |
| `total_amount` | `INTEGER` | NOT NULL, CHECK (`total_amount = subtotal + delivery_fee + service_fee`) | Server-computed ₹ |
| `delivery_address` | `TEXT` | NOT NULL | Immutable snapshot |
| `estimated_delivery_time` | `TIMESTAMPTZ` | NULL | Absolute ETA timestamp |
| `eta_minutes` | `INTEGER` | NULL, CHECK (`eta_minutes IS NULL OR eta_minutes > 0`) | Relative ETA minutes |
| `budget_override_used` | `BOOLEAN` | NOT NULL, DEFAULT `false` | Audit flag |
| `high_value_confirmed` | `BOOLEAN` | NOT NULL, DEFAULT `false` | Audit flag |
| `cancelled_at` | `TIMESTAMPTZ` | NULL | — |
| `cancellation_reason` | `TEXT` | NULL | — |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | UTC |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | UTC |

### 2.10 `order_items` (Immutable Order Snapshots)
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | — |
| `order_id` | `UUID` | FK → `orders.id` (`CASCADE`), NOT NULL | Indexed |
| `dish_id` | `VARCHAR(16)` | FK → `dishes.id` (`RESTRICT`), NOT NULL | — |
| `dish_name_snapshot` | `VARCHAR(160)` | NOT NULL | Snapshot at order time |
| `veg_type_snapshot` | `VARCHAR(16)` | NULL | Snapshot |
| `jain_friendly_snapshot` | `BOOLEAN` | NULL | Snapshot |
| `allergens_snapshot` | `JSONB` | NULL | Snapshot of allergen metadata verified at order time |
| `quantity` | `INTEGER` | NOT NULL, CHECK (`quantity > 0`) | — |
| `unit_price` | `INTEGER` | NOT NULL, CHECK (`unit_price > 0`) | Snapshot ₹ |
| `total_price` | `INTEGER` | NOT NULL, CHECK (`total_price = unit_price * quantity`) | Server-computed |

### 2.11 `order_status_history`
| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `id` | `UUID` | PK | — |
| `order_id` | `UUID` | FK → `orders.id` (`CASCADE`), NOT NULL | Indexed `(order_id, changed_at)` |
| `previous_status` | `VARCHAR(24)` | NULL | `NULL` on initial `PLACED` row; CHECK matches `ORDER_STATUSES` |
| `new_status` | `VARCHAR(24)` | NOT NULL, CHECK (`new_status IN ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')`) | — |
| `actor` | `VARCHAR(24)` | NOT NULL, CHECK (`actor IN ('user','system','simulator')`) | Who triggered transition |
| `changed_at` | `TIMESTAMPTZ` | NOT NULL | UTC |
| `description` | `TEXT` | NULL | Optional human-readable event detail |

### 2.12 `order_events` (`0005_order_events`)
Durable monotonic event log backing authenticated SSE live order tracking (`GET /api/orders/{order_id}/events`) and `Last-Event-ID` replay. See [ORDER_TRACKING.md](ORDER_TRACKING.md).

| Column | Type | Constraints | Notes |
| --- | --- | --- | --- |
| `sequence` | `BIGSERIAL` | PK | Monotonic ordering key (`evt_ord_<sequence>`) |
| `event_id` | `VARCHAR(64)` | UNIQUE, NOT NULL | Customer-facing SSE `id:` cursor |
| `order_id` | `UUID` | FK → `orders.id` (`CASCADE`), NOT NULL | Indexed `(order_id, sequence)` |
| `user_id` | `UUID` | FK → `users.id` (`CASCADE`), NOT NULL | Indexed `(user_id, sequence)` |
| `history_id` | `UUID` | UNIQUE, NULL, FK → `order_status_history.id` (`SET NULL`) | Prevents duplicate events for the same transition |
| `event_type` | `VARCHAR(40)` | NOT NULL, CHECK (`IN ('order.status_changed','order.cancelled')`) | Matches SSE `event:` header |
| `previous_status` | `VARCHAR(24)` | NULL, CHECK (same allowed statuses or NULL) | Transition source |
| `status` | `VARCHAR(24)` | NOT NULL, CHECK (allowed statuses) | Transition target |
| `actor` | `VARCHAR(24)` | NOT NULL, CHECK (`IN ('user','system','simulator')`) | Non-sensitive actor |
| `message` | `TEXT` | NOT NULL | Sanitized customer-facing message |
| `eta_minutes` | `INTEGER` | NULL | Optional ETA snapshot |
| `occurred_at` | `TIMESTAMPTZ` | NOT NULL | Indexed for 30-day retention pruning |

## 3. Idempotent Seeding Strategy (`restaurants` + `dishes`)

- Source: `data/raw/twiggy_genie_v1/restaurants.json` and `dishes.json`.
- Validate every record via Pydantic before DB write (ID format, range checks, FK presence).
- Use PostgreSQL `INSERT ... ON CONFLICT (id) DO UPDATE` inside a single transaction (or per-batch reporting with dry-run / strict mode) so re-running never creates duplicate rows and accurately reports `inserted`, `updated`, `skipped`, and `failed` counts.
- Verify post-import counts equal `120` restaurants, `3,000` dishes, `25` dishes per restaurant, and `9` closed restaurants.

## 4. User Isolation Rules

- Every query against `user_profiles`, `mcp_tokens`, `carts`, `cart_items`, `order_confirmations`, `orders`, `order_items`, and `order_status_history` must join/filter on `user_id == current_user.id`.
- `order_confirmations` rows are locked with `SELECT ... FOR UPDATE` inside the `place_order` transaction to block concurrent replay attacks.
