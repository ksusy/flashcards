# знімок контракту у spec.json без запуску сервера; оновлює еталон людина, а не тест
# запуск: uv run python -m scripts.dump_spec
import json
from pathlib import Path

from app.main import app

if __name__ == "__main__":
    # sort_keys — стабільний diff; ensure_ascii=False — описи лишаються літерами
    text = json.dumps(app.openapi(), indent=2, ensure_ascii=False, sort_keys=True)
    Path("spec.json").write_text(text + "\n", encoding="utf-8")
