# Build stage (digest-pinned Node 20 Alpine)
FROM node:20-alpine@sha256:fb4cd12c85ee03686f6af5362a0b0d56d50c58a04632e6c0fb8363f609372293 AS build
WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci

COPY . .

ARG VITE_COMMERCE_API_URL=http://localhost:8000
ARG VITE_GENIE_AGENT_URL=http://localhost:8002
ENV VITE_COMMERCE_API_URL=$VITE_COMMERCE_API_URL
ENV VITE_GENIE_AGENT_URL=$VITE_GENIE_AGENT_URL

RUN npm run build

# Runtime stage (digest-pinned Nginx Alpine with patched system packages;
# workers run unprivileged as `nginx` while master binds port 80;
# see docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md for nginxinc/nginx-unprivileged:8080 migration)
FROM nginx:1.27-alpine@sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76fb8e2f2a10 AS runtime
RUN apk upgrade --no-cache
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD wget -qO- http://127.0.0.1/healthz || exit 1
CMD ["nginx", "-g", "daemon off;"]
