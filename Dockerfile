# фіксовані версії: збірка відтворюється й через рік (latest — ні)
FROM python:3.14.0-slim-trixie
COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /usr/local/bin/uv

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /app

# залежності окремим шаром раніше за код: правка маршруту не перевстановлює пакети
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# непривілейований користувач з числовим uid; до коду, щоб шар кешувався
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
COPY start.sh ./
USER 10001

EXPOSE 8000
# 0.0.0.0: інакше uvicorn слухає лише інтерфейс усередині контейнера
# lame duck 2 с: після SIGTERM ще приймаємо, поки балансувальник бачить 503 на /readyz; далі до 5 с на хвіст
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-lame-duck", "2", "--timeout-graceful-shutdown", "5"]
