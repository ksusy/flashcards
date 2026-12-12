.PHONY: up migrate reset seed run test

# база в docker; --wait чекає healthcheck
up:
	docker compose up -d --wait db

migrate: up
	uv run alembic upgrade head

# схема з нуля: ланцюг назад до порожньої бази й знову вперед (перевіряє downgrade)
reset: up
	uv run alembic downgrade base
	uv run alembic upgrade head

seed: migrate
	uv run python -m scripts.seed

run: migrate
	uv run uvicorn app.main:app --port 8000

test: migrate
	uv run pytest
