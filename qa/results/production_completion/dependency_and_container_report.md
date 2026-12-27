# Dependency & Container Security Report

- **Audit date:** `2026-12-27`
- **Scanner:** `aquasec/trivy:latest` **`v0.77.0`** (`trivy-db:2`), `npm audit`, `pip-audit` (G4.2; zero `requirements.txt` changes since)
- **Raw artifacts:** `qa/results/production_completion/trivy/*.json`
- **Status:** **PASS** *(0 confirmed Critical/High OS or dependency vulnerabilities; 0 secrets).*

## 1. Fresh Trivy Scans on Exact Final Rebuilt QA Digests

| Image | Final OCI Index Digest (`Id`) | Size | OS / Key Pkgs | Critical / High / Med / Low / Secrets | Disposition |
| --- | --- | ---: | --- | :---: | --- |
| `twiggy-genie-qa-qa-commerce-api:latest` | `sha256:a36d9ca3f719182cf85180c289aff20244a907eb343b53ac811ba7747f6ca77b` | `258MB` | `alpine 3.25.1` (`38` pkgs) | `0 / 1* / 1* / 1* / 0` | **0 OS CVEs**, `3` non-affected `pip` metadata hits |
| `twiggy-genie-qa-qa-mcp-server:latest` | `sha256:22f46435d1a8f8ac00f709eda6f091911591c721b47c8e5fb2d40aa622a70859` | `221MB` | `alpine 3.25.1` (`38` pkgs) | `0 / 1* / 1* / 1* / 0` | **0 OS CVEs**, `3` non-affected `pip` metadata hits |
| `twiggy-genie-qa-qa-genie-agent:latest` | `sha256:2d6a625e8fa84d2a673570fad790edf3c0b74a4c0f6b0947af2e117b98d3f9c9` | `284MB` | `alpine 3.25.1` (`38` pkgs) | `0 / 1* / 1* / 1* / 0` | **0 OS CVEs**, `3` non-affected `pip` metadata hits |
| **`twiggy-genie-qa-qa-web:latest`** | `sha256:ab3035c19695c1855ae89477c423d8cd97f0916a6b9509d8bc39add861870de3` | **`106MB`** | `alpine 3.23.8` (`nginx 1.28.3-r12`, `31` pkgs) | **`0 / 0 / 0 / 0 / 0`** | **CLEAN** |

*\*`pip 26.3.1` `_vendor/vendor.txt:15` (`setuptools==70.3.0`, vendored `pkg_resources` metadata only); live installed `setuptools` is `84.2.1` — see `image_identity_and_sbom_report.md`.*

## 2. Dependency Audits

- **Frontend (`npm audit --prefix web`):** **`found 0 vulnerabilities`** (fresh run `2026-12-27`).
- **Python (`pip-audit` on all 3 services):** **`No known vulnerabilities found`** (G4.2 `task-3555`; zero `requirements.txt` modifications since).

## 3. Container Hardening Posture

All 4 application containers verified `Healthy` with non-root users (`appuser` / UID `101`), `CapDrop: [ALL]`, `SecurityOpt: [no-new-privileges:true]`, healthchecks, service dependency ordering, loopback-only host ports (`127.0.0.1`), zero embedded secrets, and minimal Alpine runtime layers (`qa-web` reduced from `120MB`/`70` pkgs to `106MB`/`31` pkgs).

**Limitations:** Images have not been pushed to a remote registry; owner must rebuild `web` with production `VITE_*` URLs, push all 4 images, and re-run Trivy on pushed registry manifest digests.
