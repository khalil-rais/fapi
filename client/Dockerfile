# Build-Kontext ist das Projektverzeichnis (siehe docker-compose.yml).
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/srv/.venv/bin:$PATH"

WORKDIR /srv

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --only-group client --no-cache

# Vom Backend werden nur Logging und MQTT-Verbindung geteilt.
COPY app/__init__.py ./app/
COPY app/core/__init__.py app/core/logging.py ./app/core/
COPY app/mqtt ./app/mqtt
COPY client ./client

RUN useradd --uid 1000 --no-create-home thermopilot
USER thermopilot

EXPOSE 8000
CMD ["uvicorn", "client.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
