from typing import Any

import pytest
from pydantic import BaseModel

from app.main import app
from app.schemas.attempt import AttemptCreate
from app.schemas.auth import RefreshIn, Register
from app.schemas.card import CardCreate, CardUpdate
from app.schemas.deck import DeckCreate, DeckCreateV2, DeckUpdate, DeckUpdateV2
from app.schemas.job import GenerateIn

# усі схеми тіла запиту; нова схема без прикладу впаде на assert
MODELS: list[type[BaseModel]] = [
    Register,
    RefreshIn,
    DeckCreate,
    DeckUpdate,
    DeckCreateV2,
    DeckUpdateV2,
    CardCreate,
    CardUpdate,
    AttemptCreate,
    GenerateIn,
]


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.__name__)
def test_model_examples_pass_own_schema(model: type[BaseModel]) -> None:
    examples = model.model_json_schema().get("examples", [])
    assert examples, f"{model.__name__} без прикладу"
    for example in examples:
        model.model_validate(example)  # ValidationError — приклад розійшовся зі своєю схемою


def named_examples() -> list[tuple[str, type[BaseModel] | None, Any]]:
    by_name = {m.__name__: m for m in MODELS}
    found = []
    for path, ops in app.openapi()["paths"].items():
        for method, op in ops.items():
            body = op.get("requestBody", {}).get("content", {}).get("application/json", {})
            model = by_name[body["schema"]["$ref"].split("/")[-1]] if body else None
            found += [
                (f"{method} {path} {k}", model, v["value"])
                for k, v in body.get("examples", {}).items()
            ]
    return found


def test_named_examples_exist_on_two_routes_and_pass() -> None:
    examples = named_examples()
    assert len({name.rsplit(" ", 1)[0] for name, _, _ in examples}) >= 2
    for _, model, value in examples:
        assert model is not None
        model.model_validate(value)


def test_every_request_body_schema_is_covered() -> None:
    # схема тіла, якої немає в MODELS, лишилася б без перевірки прикладу
    covered = {m.__name__ for m in MODELS}
    for ops in app.openapi()["paths"].values():
        for op in ops.values():
            ref = op.get("requestBody", {}).get("content", {}).get("application/json", {})
            if ref:
                assert ref["schema"]["$ref"].split("/")[-1] in covered
