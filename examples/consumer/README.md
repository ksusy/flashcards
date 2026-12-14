# Споживач API: приймальний сценарій ЛР7

Клієнт генерується зі `spec.json` і в репозиторій не потрапляє (`gen/` у `.gitignore`).
Тут лише тонкий власний шар (`sdk.py`) і сценарій (`scenario.py`).

```
uvx openapi-python-client generate --path spec.json --output-path gen/flashcards-client --meta uv --config openapi-client.yml
```

Чистий проєкт поза репозиторієм: `uv init`, `uv add <шлях>/gen/flashcards-client`, скопіювати `sdk.py` і
`scenario.py`, `uv run python scenario.py http://localhost:8000`.
