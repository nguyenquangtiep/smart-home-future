# The base image is an argument so the laboratory can pin it by digest; the default keeps the
# normal build unchanged.
ARG BASE_IMAGE=python:3.12-slim
FROM ${BASE_IMAGE}

# SMARTHOME_ENVIRONMENT=production is the fail-closed default: outside local/test the app needs
# PostgreSQL, allowed origins and real login, and refuses to start without them. The development
# Compose file overrides it with "local".
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SMARTHOME_ENVIRONMENT=production

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install . \
    && useradd --create-home --uid 10001 app
USER app

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"

# Realtime transport settings (ping 20/10 s, no compression, 4 KiB inbound, 5 s grace) are
# pinned in smarthome.api.server, not passed as uvicorn flags here.
CMD ["python", "-m", "smarthome.api.server", "--host", "0.0.0.0", "--port", "8000"]
