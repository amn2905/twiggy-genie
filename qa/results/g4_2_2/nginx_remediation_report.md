# Twiggy Genie — G4.2.2 Nginx Security Remediation Report

- **Date:** `2026-12-27`
- **Target service:** `qa-web` (`twiggy-genie-qa-qa-web:latest`) via `web/Dockerfile`
- **Status:** **REMEDIATED & VERIFIED** (`nginx 1.28.2-r1` → `1.28.3-r12`, `33` CVEs → `0` CVEs)

## 1. Root Cause Analysis

Inspecting `qa/results/g4_2_1/trivy/twiggy-genie-qa-qa-web.json` and the base image revealed:
1. `web/Dockerfile` pinned `nginxinc/nginx-unprivileged:1.28-alpine@sha256:7377697a821c131a924a7105fafbe7414db4e9fcc77a6f08f776f33f141ec3f8` (built `2026-02-23`, Alpine `3.23.3`). Pulling the remote tag confirmed it remained the latest `1.28-alpine` image on Docker Hub; `1.28.3-alpine` does not exist upstream.
2. That base image hard-pinned `nginx=1.28.2-r1` and four unused optional dynamic modules (`nginx-module-geoip=1.28.2-r1`, `nginx-module-image-filter=1.28.2-r1`, `nginx-module-njs=1.28.2.0.9.5-r1`, `nginx-module-xslt=1.28.2-r1`) inside `/etc/apk/world`.
3. Consequently, `RUN apk upgrade --no-cache` upgraded OpenSSL (`3.5.10`), curl, and busybox, while silently leaving `nginx` stuck at **`1.28.2-r1`**.
4. Alpine `v3.23/main` (`https://dl-cdn.alpinelinux.org/alpine/v3.23/main`) already publishes patched **`nginx-1.28.3-r12`** (strictly above target `1.28.3-r10`), staying on the compatible `1.28.x` branch without introducing a major/minor upgrade to `1.30.x` (`stable-alpine` ships pinned `1.30.6-r1` with `135` base CVEs until upgraded).

## 2. Change Applied (`web/Dockerfile`)

Minimal change inside the runtime stage only (zero edits to `node:20-alpine`, `package.json`, `package-lock.json`, `web/nginx.conf`, or any backend Dockerfile):

```dockerfile
USER root
# Unpin nginx from base image /etc/apk/world (1.28.2-r1), drop unused optional dynamic modules,
# and upgrade Alpine 3.23 security packages (including nginx >= 1.28.3-r10).
RUN sed -i 's/^nginx=[^ ]*$/nginx/' /etc/apk/world && \
    apk del --no-cache nginx-module-geoip nginx-module-image-filter nginx-module-njs nginx-module-xslt && \
    apk upgrade --no-cache && \
    rm -f /etc/nginx/nginx.conf.apk-new /etc/group.apk-new /etc/hostname.apk-new /etc/hosts.apk-new /etc/mtab.apk-new /etc/passwd.apk-new /etc/shadow.apk-new && \
    chown -R 101:101 /var/cache/nginx /var/log/nginx /var/lib/nginx 2>/dev/null || true
```

## 3. Before / After Remediation Record

| Field | Before (G4.2.1) | After (G4.2.2) |
| --- | --- | --- |
| **Base image** | `nginxinc/nginx-unprivileged:1.28-alpine@sha256:737769...` | Same digest-pinned `1.28-alpine` base (`--pull`) |
| **QA image digest (`ImageID`)** | `sha256:fb5441016262a7cb99a57537a1bc93d993e9a755ae226e096fc8a6d4695d6cb4` | **`sha256:54a335c5945e00e93fed6243e24f1470266a1a657cc3f49525ecdb3162d31cd5`** |
| **Build command** | Cached layer build | `docker compose -f docker-compose.qa.yml build --pull --no-cache qa-web` |
| **Build exit / log** | — | Exit `0` → `qa/results/g4_2_2/qa_web_build.log` |
| **Nginx version** | `nginx/1.28.2` (`nginx-1.28.2-r1`) | **`nginx/1.28.3` (`nginx-1.28.3-r12`)** |
| **Package repo / source** | `https://dl-cdn.alpinelinux.org/alpine/v3.23/main` | `https://dl-cdn.alpinelinux.org/alpine/v3.23/main` |
| **Alpine OS release** | `3.23.3` | **`3.23.8`** (`/etc/os-release` & `/etc/alpine-release`) |
| **Installed APK packages** | `70` (incl. 4 unused dynamic modules + 35 transitive libs) | **`31`** (`39` unused packages purged) |
| **Runtime UID / GID** | `101` (`nginx`) | `101` (`nginx`) |
| **Trivy CVEs (`C / H / M / L / U`)** | `6 / 13 / 13 / 1 / 0` (`33` total) | **`0 / 0 / 0 / 0 / 0` (`0` total)** |
| **Trivy secrets** | `0` | **`0`** |

## 4. Resolved Critical & High CVEs (Previously `nginx 1.28.2-r1`, All Now `0`)

- **Critical (`6` → `0`):** `CVE-2026-113425`, `CVE-2026-121810`, `CVE-2026-123007`, `CVE-2026-123633`, `CVE-2026-42945`, `CVE-2026-97205`.
- **High (`13` → `0`):** `CVE-2026-118899`, `CVE-2026-123634`, `CVE-2026-15176`, `CVE-2026-27651`, `CVE-2026-27654`, `CVE-2026-32647`, `CVE-2026-42055`, `CVE-2026-42533`, `CVE-2026-42946`, `CVE-2026-49975`, `CVE-2026-60005`, `CVE-2026-9256`, `CVE-2026-93479`.
- **Medium (`13` → `0`)** and **Low (`1` → `0`)**: all resolved by `nginx-1.28.3-r12` (`>= 1.28.3-r10`).
