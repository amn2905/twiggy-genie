# Twiggy Genie — G4.3 Container Image Identity & Provenance Report

- **Audit date:** `2026-12-27`
- **Engine behavior:** Docker Desktop with the **containerd image store** (`Descriptor.mediaType = application/vnd.oci.image.index.v1+json`, size `856` bytes). Under this store, `docker image inspect <tag> --format "{{.Id}}"` equals the **local OCI image index / manifest-list digest** (`Descriptor.digest` = `RepoDigests[0]`). **No image has been pushed to a remote container registry yet**, so remote registry manifest digests do not exist until an authorized CI/CD push.

## 1. Final Release-Candidate Image Identity Matrix

| Service | Local Tag | Local OCI Index Digest (`Id` / `RepoDigests[0]`) | Platform / OS | Created (UTC) | Layers | Exact Trivy Scan Artifact | Match? |
| --- | --- | --- | --- | --- | ---: | --- | :---: |
| **Commerce API** | `twiggy-genie-qa-qa-commerce-api:latest` | `sha256:2369d6ed3cef11d9dae5b2f975f07abc42a9bc1839b58ad6956fe039608b6b57` | `linux/amd64` (`alpine 3.25.1`) | `2026-12-27T04:31:45Z` | `12` | `qa/results/g4_3/trivy/twiggy-genie-qa-qa-commerce-api.json` *(G4.3 fresh re-scan)* | **YES** |
| **MCP Server** | `twiggy-genie-qa-qa-mcp-server:latest` | `sha256:981cd6366bf2bc7dc7efd8ef8dd3cb46e11f6dd1cc30c0b39c0e5f8e16a7862e` | `linux/amd64` (`alpine 3.25.1`) | `2026-12-27T04:31:45Z` | `10` | `qa/results/g4_3/trivy/twiggy-genie-qa-qa-mcp-server.json` *(G4.3 fresh re-scan)* | **YES** |
| **Genie Agent** | `twiggy-genie-qa-qa-genie-agent:latest` | `sha256:2d18195f2a5fb13a3232e3b0ecadb0ca13b2f1c1d4581176336bf2ceec679803` | `linux/amd64` (`alpine 3.25.1`) | `2026-12-27T04:31:45Z` | `12` | `qa/results/g4_3/trivy/twiggy-genie-qa-qa-genie-agent.json` *(G4.3 fresh re-scan)* | **YES** |
| **Web (Nginx)** | `twiggy-genie-qa-qa-web:latest` | `sha256:54a335c5945e00e93fed6243e24f1470266a1a657cc3f49525ecdb3162d31cd5` | `linux/amd64` (`alpine 3.23.8` / `nginx 1.28.3-r12`) | `2026-12-27T07:11:14Z` | `12` | `qa/results/g4_2_2/trivy/twiggy-genie-qa-qa-web.json` *(G4.2.2 scan)* | **YES** |

## 2. Why Backend Images Were Re-Scanned in G4.3

In G4.2.1, `task-3691` re-exported the 3 backend image tags from cache after G4.2.1's initial Trivy scan, changing their OCI index digests:
- `commerce-api`: `e8f254c91f10...` → `2369d6ed3cef...`
- `mcp-server`: `e846b4c1d5f0...` → `981cd6366bf2...`
- `genie-agent`: `8f951906d4cd...` → `2d18195f2a5f...`

Because the scanned digests in `qa/results/g4_2_1/trivy/` no longer matched the current local tags, all three backend images were **freshly re-scanned in G4.3** (`qa/results/g4_3/trivy/*.json`, Trivy `v0.77.0`, `trivy-db:2`). Every current `ImageID` now matches its Trivy JSON `Metadata.ImageID` identically.

## 3. Full OCI Digest Hierarchy for `qa-web` (From `qa/results/g4_2_2/qa_web_build.log`)

- **Manifest List / Index Digest (`Id` = `RepoDigests[0]`):** `sha256:54a335c5945e00e93fed6243e24f1470266a1a657cc3f49525ecdb3162d31cd5`
- **Child `linux/amd64` Manifest Digest:** `sha256:4d2a095a3f45013ca1ce2dfd8ddf61caf9073e520b170cbf504bd815478cbced`
- **Image Config Digest:** `sha256:b2dad8a48f608569f1082f179fcf8bda744cb76d36179e948496f2528553aee9`
- **BuildKit Attestation Manifest Digest:** `sha256:3ae1f62e2556582bf732bfdaa1892666ab50b280eda23995c9e814352f993955`
- **Trivy `ArtifactID`:** `sha256:88ea0c6120a5d4db42d97f503323d7c3765190744aacb7c8ceebebf2d3b4eece`

## 4. Base-Image Pins (Dockerfile Audit)

- All 3 Python backends: `python:3.12-alpine@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc`
- `web` build stage: `node:20-alpine@sha256:fb4cd12c85ee03686f6af5362a0b0d56d50c58a04632e6c0fb8363f609372293`
- `web` runtime stage: `nginxinc/nginx-unprivileged:1.28-alpine@sha256:7377697a821c131a924a7105fafbe7414db4e9fcc77a6f08f776f33f141ec3f8` + unpinned `nginx-1.28.3-r12` from `alpine/v3.23/main`.

## 5. Production Registry Requirement

When authorized to push to a production registry, record the **registry-assigned manifest digest** (`@sha256:...`), deploy by immutable digest (never mutable `:latest`), sign images (e.g., Cosign), and re-run Trivy against the pushed registry digest. Also note `web` QA image bakes `VITE_COMMERCE_API_URL=http://127.0.0.1:8200` and `VITE_GENIE_AGENT_URL=http://127.0.0.1:8202` — staging/prod **must** rebuild `web` with staging/prod `https://` URLs (or empty same-origin paths behind edge proxy) and re-scan that final image.
