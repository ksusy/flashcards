.PHONY: up migrate reset seed run worker test

# база в docker; --wait чекає healthcheck
up:
	docker compose up -d --wait db redis

# секрет генерується локально при першому запуску й у git не потрапляє (.env у .gitignore)
.env:
	uv run python -c "import secrets; print('JWT_SECRET=' + secrets.token_hex(32))" > .env

migrate: up .env
	uv run alembic upgrade head

# схема з нуля: ланцюг назад до порожньої бази й знову вперед (перевіряє downgrade)
reset: up .env
	uv run alembic downgrade base
	uv run alembic upgrade head

seed: migrate
	uv run python -m scripts.seed

# робітник черги — окремий процес; у make run стартує фоном поруч із сервісом
worker: migrate
	uv run dramatiq app.worker --processes 1 --threads 2

run: migrate
	uv run dramatiq app.worker --processes 1 --threads 2 &
	uv run uvicorn app.main:app --port 8000 --log-config logging.json

test: migrate
	uv run pytest --cov
