# syntax=docker/dockerfile:1

FROM python:3.12-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app
RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
RUN uv sync --frozen --no-dev

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

RUN groupadd --system relay \
    && useradd --system --gid relay --home-dir /app --shell /usr/sbin/nologin relay

WORKDIR /app
COPY --from=builder --chown=relay:relay /app/.venv /app/.venv
COPY --from=builder --chown=relay:relay /app/src /app/src
COPY --chown=relay:relay alembic.ini ./
COPY --chown=relay:relay alembic ./alembic

USER relay
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3)"

CMD ["uvicorn", "relay.main:app", "--host", "0.0.0.0", "--port", "8000"]
