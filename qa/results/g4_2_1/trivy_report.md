# Twiggy Genie — G4.2.1 Fresh Trivy Container Image Security Report

- **Scan date:** `2026-12-27` (`06:58Z`–`07:02Z`)
- **Scanner:** `aquasec/trivy:latest` **`v0.77.0`** with freshly downloaded **`mirror.gcr.io/aquasec/trivy-db:2`** (`149.36 MiB`)
- **Scanners enabled:** `vuln`, `secret`
- **Image upgrade policy:** **No automatic upgrades performed** (per G4.2.1 safety rules).
- **Raw JSON artifacts:** `qa/results/g4_2_1/trivy/` (previous G4 evidence in `qa/results/trivy/` preserved untouched).

## 1. Exact Scanned Image Digests & Summary

| Image | Final Image Digest (`ImageID`) | OS | Critical | High | Medium | Low | Unknown | Secrets | Assessment |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `twiggy-genie-qa-qa-commerce-api:latest` | `sha256:e8f254c91f109a00d2e061f04d8af0083370258c18328e4ee486c722495740e0` *(re-tagged cached build: `2369d6ed3cef...`)* | `alpine 3.25.1` | `0` | `1`\* | `1`\* | `1`\* | `0` | `0` | **0 OS CVEs; 3 stale SBOM alerts** *(runtime `setuptools=84.2.1`)* |
| `twiggy-genie-qa-qa-mcp-server:latest` | `sha256:e846b4c1d5f069af20ee92ae43f53fea12d0de3a7938602783eafac7a2360b5a` *(re-tagged cached build: `981cd6366bf2...`)* | `alpine 3.25.1` | `0` | `1`\* | `1`\* | `1`\* | `0` | `0` | **0 OS CVEs; 3 stale SBOM alerts** *(runtime `setuptools=84.2.1`)* |
| `twiggy-genie-qa-qa-genie-agent:latest` | `sha256:8f951906d4cdd10236f1d03582d2d77e43b2f6bec6b34e4ac0d6f5ac43d5fe7e` *(re-tagged cached build: `2d18195f2a5f...`)* | `alpine 3.25.1` | `0` | `1`\* | `1`\* | `1`\* | `0` | `0` | **0 OS CVEs; 3 stale SBOM alerts** *(runtime `setuptools=84.2.1`)* |
| **`twiggy-genie-qa-qa-web:latest`** | **`sha256:fb5441016262a7cb99a57537a1bc93d993e9a755ae226e096fc8a6d4695d6cb4`** | `alpine 3.23.3` | **`6`** | **`13`** | **`13`** | **`1`** | `0` | `0` | **FAIL — REAL unpatched `nginx 1.28.2-r1` (`33` CVEs, fixed in `1.28.3-r10`)** |

## 2. Backend Python Images — Stale Base-Image SBOM Reconciliation

All 3 Python backend images show identical `python-pkg` alerts (`Target: Python`, `PkgPath: None`, `DataSource: ghsa`):

- `[HIGH] CVE-2025-47273` — `setuptools 70.3.0` (fixed in `78.1.1`)
- `[MEDIUM] CVE-2026-59890` — `setuptools 70.3.0` (fixed in `83.0.0`)
- `[LOW] GHSA-xmj3-9gf7-h52w` — `setuptools 70.3.0` (fixed in `84.1.0`)

**Runtime verification inside all 3 live containers:**
- `twiggy-qa-commerce-api`: `importlib.metadata.version('setuptools')` = **`84.2.1`** (`setuptools-84.2.1.dist-info`; zero `70.3.0` files found).
- `twiggy-qa-mcp-server`: **`84.2.1`**.
- `twiggy-qa-genie-agent`: **`84.2.1`**.

Trivy itself logged `WARN Third-party SBOM may lead to inaccurate vulnerability detection`. All 3 findings come from the upstream `python:3.12-alpine` base-image SBOM attestation rather than the installed runtime package (`84.2.1` > all three fixed versions). **Alpine OS vulnerabilities across all 3 backend images: `0`. Secrets: `0`.**

## 3. `twiggy-genie-qa-qa-web:latest` — Real Installed `nginx 1.28.2-r1` Findings

Confirmed live inside `twiggy-qa-web`: `nginx version: nginx/1.28.2`, `apk list -I nginx` → **`nginx-1.28.2-r1 x86_64`** from `https://dl-cdn.alpinelinux.org/alpine/v3.23/main`. Because Docker reused the cached `RUN apk upgrade --no-cache` layer from an earlier build, the container did not pick up Alpine's patched `nginx 1.28.3-r10` package. **All `33` findings are real and have upstream fixes.**

### Critical (`6`)
| CVE | Installed → Fixed | Summary |
| --- | --- | --- |
| `CVE-2026-113425` | `1.28.2-r1` → `1.28.3-r8` | Use-after-free in worker process in mail proxy |
| `CVE-2026-121810` | `1.28.2-r1` → `1.28.3-r8` | Use-after-free in worker process when using HTTP/3 |
| `CVE-2026-123007` | `1.28.2-r1` → `1.28.3-r8` | Flow control window overflow in HTTP/2 |
| `CVE-2026-123633` | `1.28.2-r1` → `1.28.3-r8` | Use-after-free in worker process when using HTTP/2 |
| `CVE-2026-42945` | `1.28.2-r1` → `1.28.3-r1` | Arbitrary Code Execution Vulnerability |
| `CVE-2026-97205` | `1.28.2-r1` → `1.28.3-r8` | `ngx_http_core_module` vulnerability |

### High (`13`)
- `CVE-2026-118899` (`→ 1.28.3-r8`), `CVE-2026-123634` (`→ 1.28.3-r8`), `CVE-2026-15176` (`→ 1.28.3-r8`), `CVE-2026-27651` (`→ 1.28.3-r0`), `CVE-2026-27654` (`→ 1.28.3-r0`), `CVE-2026-32647` (`→ 1.28.3-r0`), `CVE-2026-42055` (`→ 1.28.3-r4`), `CVE-2026-42533` (`→ 1.28.3-r6`), `CVE-2026-42946` (`→ 1.28.3-r1`), `CVE-2026-49975` (`→ 1.28.3-r3`), `CVE-2026-60005` (`→ 1.28.3-r6`), `CVE-2026-9256` (`→ 1.28.3-r2`), `CVE-2026-93479` (`→ 1.28.3-r8`).

### Medium (`13`)
- `CVE-2026-120967` (`→ 1.28.3-r8`), `CVE-2026-123640` (`→ 1.28.3-r8`), `CVE-2026-125283` (`→ 1.28.3-r8`), `CVE-2026-132779` (`→ 1.28.3-r10`), `CVE-2026-27784` (`→ 1.28.3-r0`), `CVE-2026-28755` (`→ 1.28.3-r0`), `CVE-2026-40460` (`→ 1.28.3-r1`), `CVE-2026-40701` (`→ 1.28.3-r1`), `CVE-2026-42934` (`→ 1.28.3-r1`), `CVE-2026-48142` (`→ 1.28.3-r4`), `CVE-2026-56434` (`→ 1.28.3-r6`), `CVE-2026-95101` (`→ 1.28.3-r8`), `CVE-2026-97629` (`→ 1.28.3-r8`).

### Low (`1`)
- `CVE-2026-28753` (`→ 1.28.3-r0`).

## 4. Recommended Remediation (Requires Approval Before Upgrading Images)

1. Rebuild `web` with `--pull --no-cache` (updating `nginxinc/nginx-unprivileged:1.28-alpine` and re-running `apk upgrade --no-cache` to pull `nginx >= 1.28.3-r10`).
2. Re-run Trivy (`v0.77.0`+) against the new `web` image digest and confirm `0 CRITICAL`, `0 HIGH`.
3. Optionally re-scan the final re-tagged backend image IDs after `--pull --no-cache` prior to production cutover (zero OS CVEs expected; note stale `setuptools` SBOM upstream caveat).
