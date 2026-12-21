# Twiggy Commerce API (Phase 1 Foundation)

Authoritative PostgreSQL-backed FastAPI service for Twiggy Genie.

> **Current Phase:** Phase 1 complete and verified — Docker PostgreSQL 18.6 schema, Alembic migrations (`0001_initial_schema`), idempotent dataset importer (`120` restaurants, `3,000` dishes), health/catalog endpoints, and `18/18` pytest checks passing against isolated `twiggy_genie_test`. Authentication routes, cart, checkout, order lifecycle, MCP server, and AI agent are intentionally deferred to later phases.

## Structure

```text
commerce-api/
├── app/
│   ├── api/            # FastAPI dependencies and route modules
│   ├── core/           # Settings, Argon2id/SHA-256 security, JSON logging, middleware, error handlers
│   ├── database/       # SQLAlchemy 2.0 Base, engine, session factory, health probe
│   ├── models/         # ORM models (11 tables)
│   ├── schemas/        # Pydantic v2 request/response envelopes
│   ├── services/       # Catalog query service & idempotent dataset importer
│   ├── scripts/        # CLI entry points (seed_dataset.py)
│   ├── utils/          # Text sanitization & allergen normalization
│   └── main.py         # FastAPI app factory
├── migrations/         # Alembic migration scripts
├── tests/              # Isolated PostgreSQL & unit test suite
├── alembic.ini
├── Dockerfile
├── pytest.ini
└── requirements.txt
```

## Quick Commands (Local Docker PostgreSQL 18.6)

From the repository root:

```powershell
# 1. Configure environment variables
Copy-Item .env.example .env
# Edit .env with a local POSTGRES_PASSWORD (never commit .env)

# 2. Start PostgreSQL 18.6
docker compose up -d postgres

# 3. Install Python dependencies inside commerce-api/.venv
python -m venv commerce-api/.venv
commerce-api/.venv/Scripts/python.exe -m pip install -r commerce-api/requirements.txt

# 4. Run Alembic migrations
Set-Location commerce-api
.\.venv\Scripts\python.exe -m alembic upgrade head

# 5. Seed the official dataset (idempotent)
.\.venv\Scripts\python.exe -m app.scripts.seed_dataset

# 6. Start the API server
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 7. Run automated tests (uses isolated *_test PostgreSQL database)
.\.venv\Scripts\python.exe -m pytest
```

## Implemented Endpoints (Phase 1)

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Service liveness check |
| `GET` | `/api/health/database` | Live PostgreSQL connectivity check |
| `GET` | `/api/restaurants` | Paginated restaurant listing with `city`, `cuisine`, `search`, `is_open`, `price_band`, `min_rating` filters |
| `GET` | `/api/restaurants/{restaurant_id}` | Restaurant details and dish count |
| `GET` | `/api/restaurants/{restaurant_id}/menu` | Paginated dish menu with dietary, spice, price, and conservative `exclude_allergens` filtering |

## Dataset Seeding Options

```powershell
# Auto-select JSON (skips equivalent CSV to avoid duplicate imports)
python -m app.scripts.seed_dataset

# Import from CSV explicitly
python -m app.scripts.seed_dataset --format csv

# Strict mode (abort transaction on any validation error)
python -m app.scripts.seed_dataset --path ../data/raw/twiggy_genie_v1 --format auto --strict
```

## Neon PostgreSQL Compatibility

`app/core/config.py` automatically normalizes `postgres://`, `postgresql://`, and `postgresql+psycopg2://` URLs to `postgresql+psycopg://` while preserving `sslmode=require` and other query parameters. Pool pre-ping and connection recycling are enabled for serverless pooling.
