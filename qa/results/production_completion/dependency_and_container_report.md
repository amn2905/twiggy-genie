# Dependency & Container Security Report

- **Audit date:** `2026-12-27`
- **Scanner:** `aquasec/trivy:latest` **`v0.77.0`** (`trivy-db:2`), `npm audit`, `pip-audit` (G4.2; `requirements.txt` unchanged)
- **Raw artifacts:** `qa/results/production_completion/trivy/{commerce_api_closure_final,mcp_server_closure,genie_agent_closure}.json`
- **Status:** **PASS** *(0 Alpine OS CVEs, 0 npm vulnerabilities, 0 secrets).*

## 1. Final QA Image Digests & Fresh Trivy Scans

| Image | Final OCI Index Digest (`Id`) | Size | OS / Key Pkgs | Crit / High / Med / Low / Secrets | Disposition |
| --- | --- | ---: | --- | :---: | --- |
| **`twiggy-genie-qa-qa-commerce-api:latest`** | `sha256:fbd4473517446d25560e77f4b7c42ecc4b0670b7d228667e02fc373b09f4204e` | `258MB` | `alpine 3.25.1` (`38` pkgs) | `0 / 1* / 1* / 1* / 0` | **0 OS CVEs**, `3` non-affected `pip` metadata hits |
| **`twiggy-genie-qa-qa-mcp-server:latest`** | `sha256:9318d96c6264f05b62da1e0fdeaf640d0a445983ef1404d6feb92d86df387351` | `221MB` | `alpine 3.25.1` (`38` pkgs) | `0 / 1* / 1* / 1* / 0` | **0 OS CVEs**, `3` non-affected `pip` metadata hits |
| **`twiggy-genie-qa-qa-genie-agent:latest`** | `sha256:dc26586d2c49afb78f8e217c21caf20257dcfe8a42982654b7869f3b4b203001` | `284MB` | `alpine 3.25.1` (`38` pkgs) | `0 / 1* / 1* / 1* / 0` | **0 OS CVEs**, `3` non-affected `pip` metadata hits |
| **`twiggy-genie-qa-qa-web:latest`** *(unchanged)* | `sha256:ab3035c19695c1855ae89477c423d8cd97f0916a6b9509d8bc39add861870de3` | `106MB` | `alpine 3.23.8` (`nginx 1.28.3-r12`, `31` pkgs) | **`0 / 0 / 0 / 0 / 0`** | **CLEAN** |

*\*`CVE-2025-47273` (H), `CVE-2026-59890` (M), `GHSA-xmj3-9gf7-h52w` (L) from `pip 26.3.1` `_vendor/vendor.txt:15` (`setuptools==70.3.0`); live installed runtime `setuptools` is `84.2.1` — see [image_identity_and_sbom_report.md](image_identity_and_sbom_report.md). Note `commerce_api_closure.json` scanned intermediate build `6a0ae30c...` prior to the `CancelScope` fix; `commerce_api_closure_final.json` scans final `fbd44735...`.*

## 2. Dependency Audits
- **Frontend (`npm audit --prefix web`):** **`found 0 vulnerabilities`** (fresh run `2026-12-27`).
- **Python (`pip-audit`):** `No known vulnerabilities found` (G4.2 baseline; zero `requirements.txt` modifications since).

## 3. Container Hardening
All 3 backend Dockerfiles updated to `exec uvicorn ... --workers ${UVICORN_WORKERS:-1}` (PID 1 signal propagation intact, default `1`, verified `2`-worker multi-process spawn in `task-4145`). All 4 containers remain non-root (`appuser`/UID `101`), `CapDrop: [ALL]`, `no-new-privileges:true`, loopback-only ports, and healthchecked.

**Limitations:** Images have not been pushed to a remote registry; rebuild `web` with production `VITE_*` URLs, push all 4 images, and re-scan pushed registry manifest digests.
