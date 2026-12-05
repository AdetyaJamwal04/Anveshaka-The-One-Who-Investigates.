FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    UV_NO_CACHE=1 \
    PATH="/app/.venv/bin:${PATH}"

WORKDIR /app

# Install uv and copy dependency manifests first for layer caching & reproducible builds
RUN pip install --no-cache-dir uv

COPY pyproject.toml README.md uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Copy backend code and prepare writable runtime reports directory
COPY backend/ ./backend/
RUN useradd --create-home --shell /usr/sbin/nologin appuser && \
    mkdir -p /app/reports && \
    chown -R appuser:appuser /app

USER appuser
WORKDIR /app/backend

# Cloud Run injects PORT environment variable (default 8080)
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8080\")}/health/live', timeout=3)"]

# Run uvicorn with proxy headers enabled for Cloud Run TLS termination
CMD ["sh", "-c", "exec uvicorn api:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers"]
