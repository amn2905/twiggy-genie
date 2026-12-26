# Twiggy Genie — Dependency & Container Vulnerability Audit

- **Audit Date:** `2026-12-26`
- **Evaluated Commit:** `d83f049` (plus local Dockerfile remediation verified via Trivy)

## 1. Frontend Dependencies (`npm --prefix web audit`)

- **Baseline (`9792f65`):** `6` advisories (`2` critical dev, `3` high — `1` prod + `2` dev, `1` moderate dev).
- **Current (including `remark-gfm@^4.0.0`):** **`0` vulnerabilities** (`0` critical, `0` high, `0` moderate, `0` low).

| Package | Scope | Advisory | Severity | Remediation | Status |
| --- | --- | --- | --- | --- | --- |
| `zod` | prod | `GHSA-mrhx-c7xc-m3w5` | HIGH | Upgraded to `zod@^4.6.7` | **RESOLVED** |
| `vitest` / `tinypool` | dev | `GHSA-5gmw-xhrv-c9v3`, `GHSA-85c8-ppgw-ccpr` | CRITICAL | Upgraded to `vitest@4.1.12` | **RESOLVED** |
| `@vitest/mocker` | dev | `GHSA-82fw-gwwq-j7x9`, `GHSA-qxg6-89mg-rqv8` | MODERATE | Resolved via `vitest@4.1.12` | **RESOLVED** |
| `jsdom` / `parse5` | dev | `GHSA-wp8c-jm64-5g84` | HIGH | Upgraded to `jsdom@29.1.1` | **RESOLVED** |

## 2. Python Dependencies (`pip-audit` in `python:3.12-slim`)

| Service | Packages Scanned | Known Vulnerabilities | Status |
| --- | ---: | ---: | --- |
| `commerce-api/requirements.txt` | 43 | **`0`** (`No known vulnerabilities found`) | **PASS** |
| `mcp-server/requirements.txt` | 40 | **`0`** (`No known vulnerabilities found`) | **PASS** |
| `genie-agent/requirements.txt` | 50 | **`0`** (`No known vulnerabilities found`) | **PASS** |

## 3. Container Image Scanning (`aquasec/trivy:latest`, `HIGH,CRITICAL`, `vuln,secret`)

### Before Remediation

| Image | OS | HIGH | CRITICAL | Fixable | Secrets | Key Findings |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `twiggy-genie-qa-qa-web` | Alpine `3.21.3` | 77 | **3** | **80** | 0 | `CVE-2026-111497` (`brotli-libs`), `CVE-2026-31789` (`libcrypto3`, `libssl3`), plus `libexpat`, `libxml2`, `curl`, `libpng`, `pcre2`, `tiff`, `zlib` |
| `twiggy-genie-qa-qa-commerce-api` | Debian `13.8` | 54 | 0 | 1 | 0 | `setuptools 70.3.0` (`CVE-2025-47273`, fix `78.1.1`) + 53 unfixed Debian `13.8` OS packages |
| `twiggy-genie-qa-qa-mcp-server` | Debian `13.8` | 54 | 0 | 1 | 0 | Same as above |
| `twiggy-genie-qa-qa-genie-agent` | Debian `13.8` | 54 | 0 | 1 | 0 | Same as above |

### After Dockerfile Remediation

- `web/Dockerfile`: strict `RUN npm ci` (removed `|| npm install` fallback), added `RUN apk upgrade --no-cache` (upgraded 26 Alpine packages incl. `libcrypto3 3.3.7-r2`, `libssl3 3.3.7-r2`, `brotli-libs 1.1.1-r0`, `libexpat 2.11.0-r0`, `libxml2 2.13.9-r2`, `curl 8.14.1-r3`).
- `commerce-api/Dockerfile`, `mcp-server/Dockerfile`, `genie-agent/Dockerfile`: `RUN pip install --upgrade pip "setuptools>=78.1.1"` → installed **`setuptools==84.2.1`** and `pip==26.3.1` (verified via `pip show setuptools` and `find / -name '*setuptools*'` — zero `70.3.0` `.dist-info` files remain).

| Image | OS | HIGH | CRITICAL | Fixable (Runtime) | Secrets | Notes |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `twiggy-genie-qa-qa-web` | Alpine `3.21.3`→`3.21.10` | **`0`** | **`0`** | **`0`** | **`0`** | Fully remediated (`80 → 0`) |
| `twiggy-genie-qa-qa-commerce-api` | Debian `13.8` | 54* | **`0`** | **`0`** | **`0`** | *53 unfixed Debian `13.8` OS packages + 1 stale base-image SBOM attestation entry for `setuptools@70.3.0` (`Target: Python`, `PkgPath: None`; runtime verified `setuptools==84.2.1`) |
| `twiggy-genie-qa-qa-mcp-server` | Debian `13.8` | 54* | **`0`** | **`0`** | **`0`** | Same as above |
| `twiggy-genie-qa-qa-genie-agent` | Debian `13.8` | 54* | **`0`** | **`0`** | **`0`** | Same as above |

### Residual Container Recommendations

- Migrate `web/Dockerfile` runtime to `nginxinc/nginx-unprivileged` on port `8080` so the master process does not run as `root`.
- Pin base image tags by `@sha256:` digest and gate CI on `npm audit`, `pip-audit`, and `trivy image --ignore-unfixed --exit-code 1`.
