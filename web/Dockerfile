# Build stage
FROM node:20-alpine AS build
WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci

COPY . .

ARG VITE_COMMERCE_API_URL=http://localhost:8000
ARG VITE_GENIE_AGENT_URL=http://localhost:8002
ENV VITE_COMMERCE_API_URL=$VITE_COMMERCE_API_URL
ENV VITE_GENIE_AGENT_URL=$VITE_GENIE_AGENT_URL

RUN npm run build

# Runtime stage (static SPA server with patched Alpine packages)
FROM nginx:1.27-alpine AS runtime
RUN apk upgrade --no-cache
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD wget -qO- http://127.0.0.1/healthz || exit 1
CMD ["nginx", "-g", "daemon off;"]
