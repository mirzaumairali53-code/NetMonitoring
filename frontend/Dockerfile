# NetMonitor web - static frontend served by nginx (also proxies /api).
# Build context must be the PROJECT ROOT (see docker-compose.yml):
#   docker build -f frontend/Dockerfile .
FROM nginx:1.27-alpine

# Site configuration: static assets + /api reverse proxy to the backend service.
COPY nginx/nginx.conf /etc/nginx/conf.d/default.conf

# Static assets.
COPY frontend/ /usr/share/nginx/html/

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=3s \
  CMD wget -qO- http://127.0.0.1/ >/dev/null 2>&1 || exit 1
