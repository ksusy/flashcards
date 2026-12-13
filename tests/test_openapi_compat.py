import copy
import json
from pathlib import Path
from typing import Any

from app.main import app

# еталон специфікації в репозиторії; оновлюється лише разом із сумісною зміною
SNAPSHOT = Path("docs/openapi.json")


def type_of(spec: dict[str, Any]) -> Any:
    return spec.get("type") or spec.get("$ref") or [type_of(s) for s in spec.get("anyOf", [])]


def request_schemas(spec: dict[str, Any]) -> set[str]:
    # нове обов'язкове поле ламає лише вхід: у вихід поле додавати можна
    refs = json.dumps(
        [op.get("requestBody") for ops in spec["paths"].values() for op in ops.values()]
    )
    return {name for name in spec["components"]["schemas"] if f'/{name}"' in refs}


def breaking(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    found = []
    for path, ops in old["paths"].items():
        found += [
            f"зник маршрут {m.upper()} {path}" for m in ops if m not in new["paths"].get(path, {})
        ]
    inputs = request_schemas(new)
    for name, was in old["components"]["schemas"].items():
        now = new["components"]["schemas"].get(name)
        if now is None:
            found.append(f"зникла схема {name}")
            continue
        for field, spec in was.get("properties", {}).items():
            if field not in now.get("properties", {}):
                found.append(f"{name}.{field}: поле зникло")
            elif type_of(spec) != type_of(now["properties"][field]):
                found.append(
                    f"{name}.{field}: тип {type_of(spec)} -> {type_of(now['properties'][field])}"
                )
        if name in inputs:
            added = set(now.get("required", [])) - set(was.get("required", []))
            found += [f"{name}.{field}: нове обов'язкове поле" for field in sorted(added)]
    return found


def test_no_breaking_changes_against_snapshot() -> None:
    assert breaking(json.loads(SNAPSHOT.read_text(encoding="utf-8")), app.openapi()) == []


def test_checker_catches_each_sign_and_allows_optional_field() -> None:
    old = app.openapi()
    new = copy.deepcopy(old)
    schemas = new["components"]["schemas"]
    schemas["DeckPublic"]["properties"]["name"] = schemas["DeckPublic"]["properties"].pop("title")
    schemas["CardPublic"]["properties"]["id"] = {"type": "string"}
    schemas["DeckCreate"]["required"].append("description")
    assert set(breaking(old, new)) == {
        "DeckCreate.description: нове обов'язкове поле",
        "DeckPublic.title: поле зникло",
        "CardPublic.id: тип integer -> string",
    }
    optional = copy.deepcopy(old)
    optional["components"]["schemas"]["DeckPublic"]["properties"]["note"] = {"type": "string"}
    assert breaking(old, optional) == []
