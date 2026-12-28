# Build stage (digest-pinned Node 20 Alpine)
FROM node:20-alpine@sha256:fb4cd12c85ee03686f6af5362a0b0d56d50c58a04632e6c0fb8363f609372293 AS build
WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci

COPY . .

ARG VITE_COMMERCE_API_URL=http://localhost:8000
ARG VITE_GENIE_AGENT_URL=http://localhost:8002
ARG VITE_GOOGLE_CLIENT_ID=
ENV VITE_COMMERCE_API_URL=$VITE_COMMERCE_API_URL
ENV VITE_GENIE_AGENT_URL=$VITE_GENIE_AGENT_URL
ENV VITE_GOOGLE_CLIENT_ID=$VITE_GOOGLE_CLIENT_ID

RUN npm run build

# Runtime stage (maintained unprivileged Nginx Alpine image, UID 101, port 8080)
FROM nginxinc/nginx-unprivileged:1.28-alpine@sha256:7377697a821c131a924a7105fafbe7414db4e9fcc77a6f08f776f33f141ec3f8 AS runtime

USER root
# Unpin nginx from base image /etc/apk/world (1.28.2-r1), drop unused optional dynamic modules,
# and upgrade Alpine 3.23 security packages (including nginx >= 1.28.3-r10).
RUN sed -i 's/^nginx=[^ ]*$/nginx/' /etc/apk/world && \
    apk del --no-cache nginx-module-geoip nginx-module-image-filter nginx-module-njs nginx-module-xslt && \
    apk upgrade --no-cache && \
    rm -f /etc/nginx/nginx.conf.apk-new /etc/group.apk-new /etc/hostname.apk-new /etc/hosts.apk-new /etc/mtab.apk-new /etc/passwd.apk-new /etc/shadow.apk-new && \
    chown -R 101:101 /var/cache/nginx /var/log/nginx /var/lib/nginx 2>/dev/null || true
COPY --chown=101:101 nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build --chown=101:101 /app/dist /usr/share/nginx/html
USER 101

ENV API_UPSTREAM=http://commerce-api:8000 \
    AGENT_UPSTREAM=http://genie-agent:8002 \
    CSP_CONNECT_ORIGINS="" \
    NGINX_ENVSUBST_FILTER="^(API_UPSTREAM|AGENT_UPSTREAM|CSP_CONNECT_ORIGINS)$"

EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1
CMD ["nginx", "-g", "daemon off;"]
