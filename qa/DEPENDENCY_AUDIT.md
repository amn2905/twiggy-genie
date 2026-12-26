# Twiggy Genie — Dependency & Container Vulnerability Audit

- **Audit Date:** `2026-12-26`
- **Base Commit:** `d83f049` (`main` / `origin/main`, built on `bb6841a`)
- **Scanner Versions:** `aquasec/trivy:latest` (`trivy-db:2`, secret + vuln), `pip-audit` (in `python:3.12-slim`), `npm audit`
- **Reproducible Scripts:** [scan_containers.sh](scripts/scan_containers.sh) and [summarize_trivy.py](scripts/summarize_trivy.py)
- **Raw Scan Evidence:** `qa/results/trivy/twiggy-genie-qa-qa-*.json`

## 1. Frontend & Python Dependency Scans

- **`npm --prefix web audit`** (incl. `remark-gfm@^4.0.0`): **`0` vulnerabilities** (`zod@^4.6.7`, `vitest@4.1.12`, `jsdom@29.1.1` resolved earlier without `--force`).
- **`pip-audit` (all 3 services):**
  - `commerce-api/requirements.txt` (`43` packages): **`0` known vulnerabilities**
  - `mcp-server/requirements.txt` (`40` packages): **`0` known vulnerabilities**
  - `genie-agent/requirements.txt` (`50` packages): **`0` known vulnerabilities**

## 2. Debian `13.8` Investigation & Base-Image Comparison

The earlier `python:3.12-slim` (Debian `13.8` `trixie`) images reported **`53` OS findings (`16` unique upstream CVEs across `21` packages, `52` `affected`, `1` `fix_deferred`, `0` upstream Debian fixes available)**:

| Unique CVE | Severity / Status | Affected Debian Packages | Exposure / Mitigations |
| --- | --- | --- | --- |
| `CVE-2026-76642`, `CVE-2026-78408`, `CVE-2026-78409`, `CVE-2026-78410` | HIGH / `affected` | `util-linux` (+ `bsdutils`, `libblkid1`, `liblastlog2-2`, `libmount1`, `libsmartcols1`, `libuuid1`, `login`, `mount`) | Mount/cgroup helpers; unprivileged non-root container |
| `CVE-2026-119373`, `CVE-2026-119374`, `CVE-2026-119379`, `CVE-2026-119586`, `CVE-2026-154739`, `CVE-2026-154740` | HIGH / `affected` | `libsqlite3-0` (`3.46.1-7+deb13u2`) | FTS5/recovery CVEs; services use PostgreSQL only |
| `CVE-2025-69720` | HIGH / `affected` | `libncursesw6`, `libtinfo6`, `ncurses-base`, `ncurses-bin` | Terminal UI libs; headless uvicorn runtime |
| `CVE-2026-146838` | HIGH / `affected` | `libc6`, `libc-bin` (`2.41-12+deb13u6`) | Character conversion routine; no upstream `trixie` fix |
| `CVE-2026-16742` | HIGH / `affected` | `libsystemd0`, `libudev1` (`257.13-1~deb13u1`) | `systemd-homed` not running in container |
| `CVE-2026-54369` | HIGH / `affected` | `libacl1` (`2.3.2-2+b1`) | Symlink ACL traversal; non-root runtime |
| `CVE-2026-91094` | HIGH / `affected` | `dpkg` (`1.22.22`) | Quilt package handling; unused at runtime |
| `CVE-2026-9538` | HIGH / `fix_deferred` | `perl-base` (`5.40.1-6+deb13u1`) | `Archive::Tar` DoS; unused at runtime |

### Candidate Base-Image Comparison (Direct Trivy Scans)

| Candidate Image | OS | HIGH | CRITICAL | Fixable | Compatibility |
| --- | --- | ---: | ---: | ---: | --- |
| `python:3.12-slim` *(previous)* | Debian `13.8` | 54 | 0 | 1 | Compatible, 53 unfixed OS CVEs |
| `python:3.12-slim-bookworm` | Debian `12.15` | 87 | **2** | 0 | Rejected (worse CVEs) |
| **`python:3.12-alpine`** *(selected)* | Alpine `3.25.1` | 4 → **`0` OS** | **`0`** | 4 → **`0` OS** | **100% pure `musllinux` binary wheels (`--only-binary=:all:` passed across all 3 services)** |
| `nginxinc/nginx-unprivileged:1.27-alpine` | Alpine `3.21.3` | 75 | 3 | 78 | Documented for prod `:8080` migration |

## 3. Final Post-Remediation Trivy Results (Digest-Pinned Alpine Images)

- All 3 Python Dockerfiles migrated to **`python:3.12-alpine@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc`**, with `apk upgrade --no-cache` (patching `krb5-libs`, `sqlite-libs 3.54.1-r1`, `busybox 1.38.0-r13`, `ssl_client`, `busybox-binsh`), `"setuptools>=78.1.1"` (`84.2.1` installed), `--only-binary=:all:`, non-root `appuser`, and native `HEALTHCHECK`.
- `web/Dockerfile` pinned to `node:20-alpine@sha256:fb4cd12c85ee03686f6af5362a0b0d56d50c58a04632e6c0fb8363f609372293` (strict `npm ci`) and `nginx:1.27-alpine@sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76fb8e2f2a10` + `apk upgrade --no-cache` (26 Alpine packages upgraded incl. `libcrypto3 3.3.7-r2`, `libssl3 3.3.7-r2`, `brotli-libs 1.1.1-r0`).

| Image | OS | OS CVEs | Runtime PyPI CVEs | Stale Base-Image SBOM* | CRITICAL | Secrets |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `twiggy-genie-qa-qa-commerce-api` | Alpine `3.25.1` | **`0`** *(down from 53!)* | **`0`** | `1` (`setuptools@70.3.0`) | **`0`** | **`0`** |
| `twiggy-genie-qa-qa-mcp-server` | Alpine `3.25.1` | **`0`** *(down from 53!)* | **`0`** | `1` (`setuptools@70.3.0`) | **`0`** | **`0`** |
| `twiggy-genie-qa-qa-genie-agent` | Alpine `3.25.1` | **`0`** *(down from 53!)* | **`0`** | `1` (`setuptools@70.3.0`) | **`0`** | **`0`** |
| `twiggy-genie-qa-qa-web` | Alpine `3.21.3`→`3.21.10` | **`0`** *(down from 80!)* | n/a | `0` | **`0`** | **`0`** |

*\*Reconciliation of `setuptools@70.3.0` (`CVE-2025-47273`): Trivy emits a warning (`Third-party SBOM may lead to inaccurate vulnerability detection`) and reads `pkg:pypi/setuptools@70.3.0` from the upstream Docker Official Images attestation SBOM (`Target: Python`, `PkgPath: None`). Inside the actual built image, `pip show setuptools` confirms **`Version: 84.2.1`** and `find /usr/local/lib/python3.12 -maxdepth 3 -name '*setuptools*dist-info*'` returns **only** `setuptools-84.2.1.dist-info`. It is NOT a runtime vulnerability.*

## 4. Residual Container Notes & Accepted Low-Risk Follow-Ups

- **Alpine `3.21` EOL warning on `qa-web`:** Trivy flagged `alpine 3.21.3` as no longer receiving distribution security updates (currently **`0` CVEs** after `apk upgrade`). Plan upgrading `web/Dockerfile` to a newer supported Nginx Alpine tag (`nginx:1.29-alpine` or `nginxinc/nginx-unprivileged` on Alpine `3.22+`, port `8080`) in staging/prod.
- **Dev/test dependency (`pytest`) inside Python images:** Currently kept inside `requirements.txt` for in-container QA parity; split into `requirements-dev.txt` in a follow-up for slimmer production images.
- **Alpine `3.25` EOL metadata warning:** Trivy noted `alpine 3.25` is newer than its bundled EOL list (actively supported release).
