# Public demonstration image for a Render free web service. Build context: repository root.
# Stage 1 builds the React UI; stage 2 is the Python backend that serves both on one origin.

FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.12-slim

# staging: the non-permissive gates (PostgreSQL, allowed origins, secure cookies, no dev identity)
# apply. The demo seed is additionally gated by SMARTHOME_DEMO_SEED_ENABLED (see render.yaml).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SMARTHOME_ENVIRONMENT=staging \
    SMARTHOME_DEV_IDENTITY_ENABLED=false \
    SMARTHOME_WEB_DIST_DIR=/app/web/dist

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install . \
    && useradd --create-home --uid 10001 app

COPY --from=web /web/dist ./web/dist
COPY deploy/render/start.sh ./start.sh
RUN chmod 0755 /app/start.sh && chown -R app:app /app/web/dist
USER app

EXPOSE 10000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT','10000'), timeout=4)"

CMD ["/app/start.sh"]
