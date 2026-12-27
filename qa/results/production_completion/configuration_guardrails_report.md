# Configuration Guardrails Report

- **Audit date:** `2026-12-27`
- **Scope:** `validate_production_safety()` across `commerce-api`, `mcp-server`, `genie-agent`, plus structured JSON log redaction across all three backend loggers.
- **Status:** **PASS**

## 1. Defects Fixed in `commerce-api/app/core/config.py`

All four previously open `commerce-api` production validator gaps were closed (plus `COOKIE_SAMESITE=none` check and strict non-disclosure of secrets/credentials):

| Gap | Fail-Closed Rule Implemented (`APP_ENV=production`) |
| --- | --- |
| **A. Weather** | Rejects `WEATHER_ENABLED=true` with non-`https://` `OPEN_METEO_BASE_URL`, placeholder `OPEN_METEO_API_KEY`, or free `api.open-meteo.com` without `OPEN_METEO_API_KEY` or `WEATHER_LICENSE_ACKNOWLEDGED=true`. |
| **B. Logging** | Rejects `LOG_LEVEL=DEBUG` and unrecognized levels outside `{INFO, WARNING, WARN, ERROR, CRITICAL}`. |
| **C. Database URL** | Parses via `urlsplit()`; rejects non-PostgreSQL scheme, missing host, loopback hosts (`localhost`, `127.0.0.1`, `::1`, `0.0.0.0`), missing password, and weak/default/placeholder passwords without printing URLs or credentials. |
| **D. CORS** | Rejects empty `CORS_ORIGINS`, wildcard `*`, and any insecure `http://` origin. |
| **E. Cookie SameSite** | Rejects `COOKIE_SAMESITE=none` when `COOKIE_SECURE=false`. |

## 2. Log Redaction Hardening (All 3 Backend Services)

Updated `scrub_text()` in `commerce-api/app/core/logging.py`, `mcp-server/app/logging/setup.py`, and `genie-agent/app/observability/logging.py` to uniformly scrub opaque tokens (`tg_mcp_*`, `tg_conf_*`, `tg_inv_*`, `tg_grp_*`), Groq/OpenAI/Gemini keys (`gsk_*`, `sk-*`, `AIza*`, `AQ.*`), JWTs (`eyJ...`), `Bearer` headers, and PostgreSQL/Redis URL credentials (`postgres(ql)://`, `redis(s)://`).

## 3. Verification Results

- `commerce-api/tests/test_production_validator.py`: **`26/26 PASS`** (valid prod, safe dev/QA, all invalid/missing/weak cases, zero secret leakage, `scrub_text()` redaction).
- `commerce-api/tests/test_qa_security_regressions.py::test_httponly_cookie_csrf_security_headers_and_prod_validator`: **`1/1 PASS`** (with `RATE_LIMIT_ENABLED=true`).
- `mcp-server/tests/test_production_validator.py`: **`15/15 PASS`**.
- `genie-agent/tests/test_production_validator.py`: **`16/16 PASS`** (fixed test env isolation using `monkeypatch.delenv` for `GENIE_LLM_API_KEY`/`LLM_API_KEY`).

**Limitations:** External production secret managers are not provisioned in this repo audit; owner must supply real production secrets at deployment.
