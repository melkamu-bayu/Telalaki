# syntax=docker/dockerfile:1
# Backend image (DOC-20 §6): one image for api/realtime/worker/scheduler/migrate.
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
# uv sync steps mount a BuildKit cache at /root/.cache/uv: rebuilds reuse downloaded packages,
# and the cache never becomes part of an image (UV_LINK_MODE=copy).

# ---- dependencies + project (no dev tools) ----
FROM base AS builder
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-editable

# ---- local development: dev tools, editable source mounted at /app/src, auto-reload ----
FROM base AS dev
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen
COPY alembic.ini ./
COPY migrations ./migrations
CMD ["uvicorn", "telalaki.entrypoints.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "/app/src"]

# ---- runtime (default target): non-root, tini, no build tools ----
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/opt/venv/bin:$PATH
# Security updates for the base image's OS packages (Trivy gate in CI).
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get install -y --no-install-recommends tini \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin telalaki
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY alembic.ini ./
COPY migrations ./migrations
COPY --chmod=0755 scripts/entrypoint.sh /app/entrypoint.sh
USER 10001
EXPOSE 8000 8001
ENTRYPOINT ["tini", "--", "/app/entrypoint.sh"]
