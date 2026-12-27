# Twiggy Genie — G4.3 Backend `setuptools 70.3.0` SBOM Discrepancy Report

- **Investigation date:** `2026-12-27`
- **Images investigated:** `twiggy-genie-qa-qa-commerce-api:latest` (`sha256:2369d6ed3cef...`), `twiggy-genie-qa-qa-mcp-server:latest` (`sha256:981cd6366bf2...`), `twiggy-genie-qa-qa-genie-agent:latest` (`sha256:2d18195f2a5f...`)
- **Evidence:** `qa/results/g4_3/trivy/*.json` + live container inspection (`task-3804`, `task-3816`, and `_vendor` listing)

## 1. Root Cause Correction & Forensic Proof

Earlier G4.2/G4.2.1 notes attributed the `setuptools 70.3.0` findings to an "upstream `python:3.12-alpine` base-image SBOM attestation." **Direct layer forensics in G4.3 proved the exact source:**

1. Trivy reported **three different layer `DiffID`s** — one unique to each service's `RUN pip install --upgrade pip "setuptools>=78.1.1" && pip install --only-binary=:all: -r requirements.txt` layer:
   - `commerce-api`: `sha256:f6b41cbbda074ba3d32b747bb599e01bd6047b69c9666e67af19f9ec3ee1720d`
   - `mcp-server`: `sha256:1bf1d3ac6cf039caad7c97b04c011383a8ec97128cb4297256eec5f9d2aed035`
   - `genie-agent`: `sha256:7a31fa72a0cb62d512752a136477fa678a71bbb5dfbfc294de87fbc203d56623`
2. Inside **all three** live containers:
   - Installed `pip`: **`26.3.1`** (`/usr/local/lib/python3.12/site-packages/pip-26.3.1.dist-info/METADATA`)
   - Installed `setuptools`: **`84.2.1`** (`/usr/local/lib/python3.12/site-packages/setuptools-84.2.1.dist-info`) — **strictly greater than all three fixed versions (`78.1.1`, `83.0.0`, `84.1.0`)**.
   - `/usr/local/lib/python3.12/site-packages/pip/_vendor/` contains **NO `setuptools/` directory** — only `pkg_resources/` (vendored runtime resource helper), `vendor.txt`, and `bom.cdx.json`.
   - Line `15` of `/usr/local/lib/python3.12/site-packages/pip/_vendor/vendor.txt` inside **`pip 26.3.1`** reads:
     ```
     15:setuptools==70.3.0
     ```
   - Trivy `v0.77.0` parsed `pip/_vendor/vendor.txt` (or `bom.cdx.json`) as `Target: Python`, `Class: lang-pkgs`, `Type: python-pkg`, `PkgPath: None` and emitted `setuptools@70.3.0` vulnerabilities!
   - *(Separately, CPython's stdlib `/usr/local/lib/python3.12/ensurepip/_bundled/pip-25.0.1-py3-none-any.whl` sits dormant and unexecuted.)*
3. **Note on `base image` `python:3.12-alpine`:** The base image contains `pip 25.0.1`, whose `pip/_vendor/vendor.txt:16` also reads `setuptools==70.3.0` with no `pip/_vendor/setuptools/` directory. Upgrading `pip` to `26.3.1` carried forward the same `vendor.txt` line declaring `pkg_resources`'s upstream origin version (`setuptools==70.3.0`).

## 2. Package-Level Finding Dispositions (No Blind Suppression)

| CVE / GHSA | Severity | Reported Pkg / Fix | Actual Runtime Pkg | Affected Subsystem & Reachability | Disposition |
| --- | :---: | --- | --- | --- | --- |
| `CVE-2025-47273` | HIGH | `setuptools 70.3.0` → `78.1.1` | `setuptools 84.2.1` *(patched)*; `pip 26.3.1` `_vendor/pkg_resources` only | Path traversal in `setuptools.package_index.PackageIndex` — **not present** in `pip._vendor.pkg_resources` and unreachable in FastAPI/MCP server runtime | **NON-AFFECTED (vendored metadata / patched runtime `84.2.1`)** |
| `CVE-2026-59890` | MEDIUM | `setuptools 70.3.0` → `83.0.0` | `setuptools 84.2.1` *(patched)*; `pip 26.3.1` `_vendor/pkg_resources` only | `MANIFEST.in` exclusion bypass in `sdist` builds — **no `sdist` builds run in production containers** | **NON-AFFECTED (vendored metadata / patched runtime `84.2.1`)** |
| `GHSA-xmj3-9gf7-h52w` | LOW | `setuptools 70.3.0` → `84.1.0` | `setuptools 84.2.1` *(patched)*; `pip 26.3.1` `_vendor/pkg_resources` only | Windows path escape via `namespace_packages.txt` — Linux Alpine containers, no Windows packaging | **NON-AFFECTED (OS mismatch & vendored metadata / patched runtime `84.2.1`)** |

## 3. Operational Follow-Up (Optional Hardening, Not Blocking Staging)

- Do **not** add blanket `.trivyignore` entries. Document these three exact CVEs with the runtime `setuptools 84.2.1` + `pip._vendor/vendor.txt` evidence in your vulnerability-management register.
- Future image optimization: consider removing `pip` / `ensurepip` or switching to a multi-stage venv copy without `pip` in final runtime images, which eliminates both the `pip._vendor/vendor.txt` scanner noise and the `pip` binary attack surface entirely.
- **Alpine OS vulnerabilities across all 3 backend images:** **`0`**. **Secrets:** **`0`**.
