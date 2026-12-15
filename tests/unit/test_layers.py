from pathlib import Path

import pytest

# шар -> заборонені в ньому імпорти
FORBIDDEN = {
    "app/api": ("sqlalchemy",),
    "app/services": ("fastapi", "starlette", "app.api"),
    "app/repositories": ("fastapi", "starlette", "app.api", "app.services"),
}


def violations(layer: str, banned: tuple[str, ...]) -> list[str]:
    found = []
    for path in Path(layer).rglob("*.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            words = line.split()
            if words[:1] in (["import"], ["from"]) and words[1].startswith(banned):
                found.append(f"{path}: {line.strip()}")
    return found


@pytest.mark.parametrize("layer", FORBIDDEN)
def test_layer_imports(layer: str) -> None:
    assert violations(layer, FORBIDDEN[layer]) == []
