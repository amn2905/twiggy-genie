# Image Identity & Backend SBOM Consolidated Report

Detailed forensic evidence: [`qa/results/g4_3/image_identity_report.md`](../g4_3/image_identity_report.md), [`qa/results/g4_3/backend_sbom_discrepancy_report.md`](../g4_3/backend_sbom_discrepancy_report.md), [`qa/results/g4_2_2/trivy_final_report.md`](../g4_2_2/trivy_final_report.md).

## 1. Final Local OCI Index Digests (`linux/amd64`, containerd store)

No image has been pushed to a remote registry yet (`RepoDigests` are local-only).

| Service | Local Tag | Local OCI Index Digest (`Id` / `RepoDigests[0]`) | OS / Key Package | Trivy JSON (`v0.77.0`, `trivy-db:2`) | Critical / High / Med / Low / Secrets |
| --- | --- | --- | --- | --- | :---: |
| Commerce API | `twiggy-genie-qa-qa-commerce-api:latest` | `sha256:2369d6ed3cef11d9dae5b2f975f07abc42a9bc1839b58ad6956fe039608b6b57` | `alpine 3.25.1` (`setuptools 84.2.1`) | `qa/results/g4_3/trivy/twiggy-genie-qa-qa-commerce-api.json` | `0 / 1* / 1* / 1* / 0` |
| MCP Server | `twiggy-genie-qa-qa-mcp-server:latest` | `sha256:981cd6366bf2bc7dc7efd8ef8dd3cb46e11f6dd1cc30c0b39c0e5f8e16a7862e` | `alpine 3.25.1` (`setuptools 84.2.1`) | `qa/results/g4_3/trivy/twiggy-genie-qa-qa-mcp-server.json` | `0 / 1* / 1* / 1* / 0` |
| Genie Agent | `twiggy-genie-qa-qa-genie-agent:latest` | `sha256:2d18195f2a5fb13a3232e3b0ecadb0ca13b2f1c1d4581176336bf2ceec679803` | `alpine 3.25.1` (`setuptools 84.2.1`) | `qa/results/g4_3/trivy/twiggy-genie-qa-qa-genie-agent.json` | `0 / 1* / 1* / 1* / 0` |
| Web (Nginx) | `twiggy-genie-qa-qa-web:latest` | `sha256:54a335c5945e00e93fed6243e24f1470266a1a657cc3f49525ecdb3162d31cd5` | `alpine 3.23.8` (`nginx 1.28.3-r12`, `31` pkgs) | `qa/results/g4_2_2/trivy/twiggy-genie-qa-qa-web.json` | **`0 / 0 / 0 / 0 / 0`** |

## 2. Backend `setuptools 70.3.0` Disposition (`*`)

All 3 findings originate from line `15` of `/usr/local/lib/python3.12/site-packages/pip/_vendor/vendor.txt` inside `pip 26.3.1` (`setuptools==70.3.0`, referencing vendored `pkg_resources` only — no `pip/_vendor/setuptools/` directory exists). Actual installed runtime `setuptools` is **`84.2.1`** (> all fixed versions). **Zero blind suppressions applied.**

- `CVE-2025-47273` (`HIGH`, fix `78.1.1`) → **NON-AFFECTED** (`PackageIndex` absent from `pip._vendor.pkg_resources`; runtime `84.2.1`).
- `CVE-2026-59890` (`MEDIUM`, fix `83.0.0`) → **NON-AFFECTED** (`sdist` builds not executed at runtime; runtime `84.2.1`).
- `GHSA-xmj3-9gf7-h52w` (`LOW`, fix `84.1.0`) → **NON-AFFECTED** (Windows-only path escape; Linux Alpine containers; runtime `84.2.1`).

Note: `qa-web` bakes local QA `VITE_*` URLs; rebuild with staging/prod URLs, push all 4 images to a private registry, record registry manifest digests, and re-run Trivy before cutover.
