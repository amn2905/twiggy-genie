# Image Identity & Backend SBOM Consolidated Report

- **Updated:** `2026-12-27` (reflects final rebuilt images from `task-3921`, freshly scanned in `task-3931`)
- **Engine store:** Docker Desktop containerd image store (`Id` = `Descriptor.digest` = local `application/vnd.oci.image.index.v1+json` digest). **No image has been pushed to a remote registry yet.**
- **Detailed prior forensics:** [`qa/results/g4_3/image_identity_report.md`](../g4_3/image_identity_report.md), [`qa/results/g4_3/backend_sbom_discrepancy_report.md`](../g4_3/backend_sbom_discrepancy_report.md).

## 1. Final Rebuilt Image Identity Matrix

| Service | Local Tag | Local OCI Index Digest (`Id`) | Platform / OS | Fresh Trivy JSON (`v0.77.0`) | C / H / M / L / Secrets |
| --- | --- | --- | --- | --- | :---: |
| Commerce API | `twiggy-genie-qa-qa-commerce-api:latest` | `sha256:a36d9ca3f719182cf85180c289aff20244a907eb343b53ac811ba7747f6ca77b` | `linux/amd64` (`alpine 3.25.1`) | `qa/results/production_completion/trivy/twiggy-genie-qa-qa-commerce-api.json` | `0 / 1* / 1* / 1* / 0` |
| MCP Server | `twiggy-genie-qa-qa-mcp-server:latest` | `sha256:22f46435d1a8f8ac00f709eda6f091911591c721b47c8e5fb2d40aa622a70859` | `linux/amd64` (`alpine 3.25.1`) | `qa/results/production_completion/trivy/twiggy-genie-qa-qa-mcp-server.json` | `0 / 1* / 1* / 1* / 0` |
| Genie Agent | `twiggy-genie-qa-qa-genie-agent:latest` | `sha256:2d6a625e8fa84d2a673570fad790edf3c0b74a4c0f6b0947af2e117b98d3f9c9` | `linux/amd64` (`alpine 3.25.1`) | `qa/results/production_completion/trivy/twiggy-genie-qa-qa-genie-agent.json` | `0 / 1* / 1* / 1* / 0` |
| Web (Nginx) | `twiggy-genie-qa-qa-web:latest` | `sha256:ab3035c19695c1855ae89477c423d8cd97f0916a6b9509d8bc39add861870de3` | `linux/amd64` (`alpine 3.23.8`, `nginx 1.28.3-r12`) | `qa/results/production_completion/trivy/twiggy-genie-qa-qa-web.json` | **`0 / 0 / 0 / 0 / 0`** |

## 2. Backend `setuptools 70.3.0` Package-Level Disposition (`*`)

All 3 alerts (`CVE-2025-47273` HIGH, `CVE-2026-59890` MEDIUM, `GHSA-xmj3-9gf7-h52w` LOW) come from **line `15` of `/usr/local/lib/python3.12/site-packages/pip/_vendor/vendor.txt`** inside `pip 26.3.1` (`setuptools==70.3.0`, referencing vendored `pkg_resources` only — no `pip/_vendor/setuptools/` directory exists). Actual installed runtime `setuptools` is **`84.2.1`** (> all fixed versions `78.1.1`, `83.0.0`, `84.1.0`). Disposition: **`NON-AFFECTED`** across all 3 entries (zero blind suppressions applied).
