import json
from pathlib import Path

from app.main import app

SPEC = Path("spec.json")


def test_openapi_not_changed_silently() -> None:
    saved = json.loads(SPEC.read_text(encoding="utf-8"))
    # тест не оновлює еталон: це свідома дія людини, і рецензент бачить її в diff злиття
    assert app.openapi() == saved, (
        "Контракт API змінився, а spec.json — ні. Перевір, чи зміна сумісна "
        "(tests/test_openapi_compat.py), онови еталон: `uv run python -m scripts.dump_spec`, "
        "підніми info.version у app/docs.py і допиши рядок у docs/CHANGELOG.md."
    )
