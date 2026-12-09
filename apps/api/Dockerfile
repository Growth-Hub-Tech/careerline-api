# The API image: the web server (default command) and the background worker
# (`python -m app.worker`) run from it. deploy/docker-compose.yml runs both, with Postgres and
# Caddy (HTTPS). Settings come from the environment, never from a file in the image.
FROM python:3.13-slim

LABEL org.opencontainers.image.source=https://github.com/Growth-Hub-Tech/careerline-api

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first, so a code change does not reinstall them
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini ./
COPY app ./app
COPY migrations ./migrations
COPY scripts ./scripts
COPY seeds ./seeds

# Never run as root
RUN useradd --system --uid 10001 --no-create-home careerline
USER careerline

EXPOSE 8000

# Liveness only (no database call); /readyz is what a deploy waits for
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/healthz', timeout=4)"]

# Migrates the database (and loads seed and demo data when APP_ENV=staging), then serves
CMD ["bash", "scripts/start.sh"]
