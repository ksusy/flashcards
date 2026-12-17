# образ лише для робітника черги (docker compose --profile worker); сервіс запускає make run
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH"
WORKDIR /app
# залежності окремим шаром раніше за код
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app ./app
CMD ["dramatiq", "app.worker", "--processes", "1", "--threads", "2"]
