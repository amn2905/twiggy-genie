# Twiggy Genie — Frontend Dependency Remediation Audit

- **Audit Date:** `2026-12-26`
- **Target:** `web/package.json` & `web/package-lock.json`
- **Baseline:** `6` advisories (`2` critical dev, `3` high — `1` prod + `2` dev, `1` moderate dev)
- **Post-Remediation `npm audit`:** **`0` vulnerabilities** (`0` critical, `0` high, `0` moderate, `0` low; `229` prod + `190` dev = `419` dependencies)

## Remediation Table

| Package | Scope | Advisory | Severity | Affected Range | Remediation Applied | Status |
| --- | --- | --- | --- | --- | --- | --- |
| `zod` | **prod** | `GHSA-mrhx-c7xc-m3w5` (CWE-770 memory exhaustion on oversized constrained collections) | HIGH | `<4.6.6` | Upgraded to `zod@^4.6.7` (compatible with `@hookform/resolvers@^5.0.1` peer range `^3.25.0 \|\| ^4.0.0`) | **RESOLVED** |
| `vitest` / `tinypool` | dev | `GHSA-5gmw-xhrv-c9v3`, `GHSA-85c8-ppgw-ccpr` (CWE-1321/94 prototype pollution gadget) | CRITICAL | `vitest <=4.1.10`, `tinypool <=2.1.1` | Upgraded to `vitest@4.1.12` (compatible with Vite `6.x` & Node `20.x`) | **RESOLVED** |
| `@vitest/mocker` | dev | `GHSA-82fw-gwwq-j7x9`, `GHSA-qxg6-89mg-rqv8` | MODERATE | `<=4.1.11` | Resolved via `vitest@4.1.12` | **RESOLVED** |
| `jsdom` / `parse5` | dev | `GHSA-wp8c-jm64-5g84` (CWE-248 DoS on invalid low-surrogate pairing) | HIGH | `jsdom 20.0.0–27.0.0`, `parse5 >=7.0.0 <8.1.1` | Upgraded to `jsdom@29.1.1` (Node `>=20.19.0`; verified on `v20.20.0`) | **RESOLVED** |

## Compatibility Verification

- No `--force` or indiscriminate upgrades used.
- `npm --prefix web run typecheck`: clean (`exit 0`).
- `npm --prefix web run test`: **6 files, 16 passed** on `vitest v4.1.12`.
- `npm --prefix web run build`: clean (`exit 0`); Tailwind `.\[-\:\\s\]` warning also eliminated by updating `web/src/lib/voice/tts.ts`.
- Python backend dependencies (`commerce-api`, `mcp-server`, `genie-agent`): added `redis>=5.0.0,<7.0.0` for distributed rate limiting. No Python CVE scanner (`pip-audit`) is pre-installed in this host environment; running `pip-audit` in CI is recommended before public release.
