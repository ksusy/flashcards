# тонкий власний шар поверх згенерованого клієнта: повтор на 503 і виняток на 409;
# згенерований код не правиться — його затре наступна генерація
import time
from collections.abc import Callable
from typing import Any

from flashcards_client.models import Problem
from flashcards_client.types import Response


class ConflictError(Exception):
    """409: запит суперечить стану (дубль, архівна колода, ліміт карток)."""

    def __init__(self, problem: Problem) -> None:
        super().__init__(f"{problem.type_}: {problem.detail}")
        self.problem = problem


class ApiError(Exception):
    """Будь-яка інша відмова у форматі problem+json."""

    def __init__(self, status: int, problem: Any) -> None:
        detail = problem.detail if isinstance(problem, Problem) else problem
        super().__init__(f"{status}: {detail}")
        self.status, self.problem = status, problem


def call(
    operation: Callable[..., Response[Any]], *args: Any, retries: int = 3, **kwargs: Any
) -> Any:
    # 503 — сервіс сам просить повторити через Retry-After; 409 — правило, повтор не допоможе
    for attempt in range(retries):
        response = operation(*args, **kwargs)
        status = int(response.status_code)
        if status == 503 and attempt < retries - 1:
            time.sleep(int(response.headers.get("retry-after", "1")))
            continue
        if status == 409:
            raise ConflictError(response.parsed)
        if status >= 400:
            raise ApiError(status, response.parsed)
        return response.parsed
    raise ApiError(503, "сервіс недоступний після повторів")
