# Twiggy Genie — G4.2.2 Final Trivy Security Report

- **Scan timestamp:** `2026-12-27T07:12:18.413458616Z`
- **Scanner:** `aquasec/trivy:latest` **`v0.77.0`** (`trivy-db:2`, freshly downloaded `2026-12-27T06:59Z`)
- **Scanners enabled:** `vuln`, `secret`
- **Suppression / `.trivyignore`:** **None** (all severities `UNKNOWN,LOW,MEDIUM,HIGH,CRITICAL` scanned)
- **Raw JSON artifact:** `qa/results/g4_2_2/trivy/twiggy-genie-qa-qa-web.json`

## 1. Acceptance Gate Result: **PASS**

| Image | Immutable Digest (`ImageID`) | Target / Packages | Critical | High | Medium | Low | Unknown | Secrets | Status |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| **`twiggy-genie-qa-qa-web:latest`** | `sha256:54a335c5945e00e93fed6243e24f1470266a1a657cc3f49525ecdb3162d31cd5` | `alpine 3.23.8` (`31` pkgs)\* | **`0`** | **`0`** | **`0`** | **`0`** | **`0`** | **`0`** | **PASS** |

*\*Note on Trivy Target label:* Trivy printed `alpine 3.23.3` in its metadata banner; live `/etc/os-release` and `/etc/alpine-release` inside the running container confirm `VERSION_ID=3.23.8` and `nginx/1.28.3` (`nginx-1.28.3-r12`).

## 2. Backend Python Images (Unchanged Since G4.2.1 Scan)

No backend Dockerfile or Python dependency was modified in G4.2.2. Verified G4.2.1 scan (`qa/results/g4_2_1/trivy_report.md`):
- `commerce-api`, `mcp-server`, `genie-agent` (`alpine 3.25.1`): **`0` Alpine OS CVEs, `0` secrets**, and `3` identical stale upstream base-image SBOM alerts referencing `setuptools 70.3.0` (`CVE-2025-47273`, `CVE-2026-59890`, `GHSA-xmj3-9gf7-h52w`), while live runtime inside all 3 containers is **`setuptools 84.2.1`** (> all fixed versions).

## 3. Acceptance Criteria Verification

- `0 Critical`: **PASS** (`0`)
- `0 High`: **PASS** (`0`)
- All remaining Medium and Low findings documented: **PASS** (`0` Medium, `0` Low, `0` Unknown)
- `0` confirmed secrets: **PASS** (`0`)
- No suppressed vulnerabilities: **PASS** (zero ignore flags, zero `.trivyignore`)

Before any future production cutover, re-run Trivy against the final pushed registry digests with a fresh `trivy-db:2` update.
