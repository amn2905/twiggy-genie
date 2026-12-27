# G4 Controlled Load Test Report

- Generated: `2026-12-27T04:05:05.281091+00:00`
- PostgreSQL QA connections (post-load): `8`
- Redis memory: `1.19M` (peak `1.26M`)
- MCP `/ready`: HTTP `200` in `8.99 ms`

## HTTP Concurrency Tiers

| Concurrency | Total Reqs | Duration (s) | RPS | Avg (ms) | P50 (ms) | P95 (ms) | P99 (ms) | Non-429 Errors | HTTP 429 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 50 | 0.294 | 170.34 | 27.42 | 27.4 | 48.75 | 56.94 | 0 | 0 |
| 10 | 80 | 0.413 | 193.78 | 46.95 | 48.62 | 73.47 | 88.85 | 0 | 0 |
| 25 | 150 | 0.767 | 195.48 | 116.38 | 120.79 | 179.94 | 218.9 | 0 | 0 |
| 50 | 200 | 1.395 | 143.38 | 273.13 | 270.51 | 567.7 | 706.74 | 0 | 117 |

## Concurrent SSE Test (5 Users × 2 Tabs = 10 Streams)

- Attempted: `10`
- Opened HTTP 200: `0`
- Errors: `10`
- Connect P50 / P95: `0.0 ms` / `0.0 ms`
