FROM node:24-slim AS ui

WORKDIR /ui
COPY app/ui/package.json app/ui/package-lock.json app/ui/.npmrc ./
RUN npm ci --no-audit --no-fund
COPY app/ui ./
RUN npm run build

FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/srv/.venv/bin:$PATH"

WORKDIR /srv

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache

COPY app ./app
COPY --from=ui /ui/dist ./app/ui/dist
# Für den Service `migrate` in docker-compose.yml
COPY alembic.ini ./
COPY alembic ./alembic

RUN useradd --system --no-create-home thermopilot
USER thermopilot

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
