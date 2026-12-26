# Twiggy Genie — Weather & Contextual Recommendations QA Report

- **Raw Data:** [qa/results/weather_results.json](results/weather_results.json)
- **Automated Tests:** `commerce-api/tests/test_groups_and_suggestions.py` + `test_qa_security_regressions.py` + live QA (`5 / 5 PASS`).

## 1. Live & Fault-Injection Results

| Scenario | Result | Detail |
| --- | --- | --- |
| Live Open-Meteo Bengaluru | PASS | `24.9°C`, `observed_at: 2026-12-26T10:15`, CC BY 4.0 attribution returned |
| Cache hit | PASS | Second call served from `open_meteo_cache` (`is_stale: false`) |
| Unknown city (`UnknownCityXYZ`) | PASS | Honest `source: "unavailable"`, no fabricated coordinates |
| Genie proxy (`GET /api/genie/suggestions`) | PASS | `200 OK` |
| Invalid coords (`lat=120`, `lat=NaN`) (`QA-006`) | PASS | Rejected cleanly as `unavailable` without upstream call |
| Malformed non-object JSON & `NaN` temperature (`QA-006`) | PASS | Fails closed to `unavailable` |
| Missing `current.time` (`QA-006`) | PASS | Preserves `observed_at: None` (no fabricated UTC timestamp) |
| HTTP `429` & `503` expired-cache fallback | PASS | `429` → `unavailable`; expired cache + `503` → honest `stale_cache` (`is_stale: true`) |
| Guardrails & zero side effects | PASS | All returned dishes `veg`, peanut-free, `<= ₹400`; cart untouched |
| Meal periods (`Asia/Kolkata`) | PASS | `breakfast`, `lunch`, `evening_snacks`, `dinner`, `late_night` verified |

## 2. Commercial Terms Note

Open-Meteo's free tier is restricted to **non-commercial use** with CC BY 4.0 attribution. Commercial production deployments require a paid Open-Meteo plan, self-hosted Open-Meteo (AGPLv3), or `WEATHER_ENABLED=false`.
