# ієрархія повторює каталог docs/errors.md рядок у рядок; формат відповіді знає лише обробник
from typing import Any, ClassVar


class AppError(Exception):
    # усталені значення — 500: забутий status помітний у моніторингу, а не проскакує тихо
    status: ClassVar[int] = 500
    code: ClassVar[str] = "internal"
    title: ClassVar[str] = "Внутрішня помилка"
    headers: ClassVar[dict[str, str]] = {}

    def __init__(self, detail: str = "", **extra: Any) -> None:
        super().__init__(detail)
        self.detail, self.extra = detail, extra


class EmptyUpdate(AppError):
    status, code, title = 400, "empty-update", "Порожня зміна"


class Unauthorized(AppError):
    status, code, title = 401, "unauthorized", "Потрібна автентифікація"
    headers = {"WWW-Authenticate": "Bearer"}


class Forbidden(AppError):
    status, code, title = 403, "forbidden", "Недостатньо прав"


class NotFound(AppError):
    status, code, title = 404, "not-found", "Ресурс не знайдено"


class MethodNotAllowed(AppError):
    status, code, title = 405, "method-not-allowed", "Метод не підтримується"


class Duplicate(AppError):
    status, code, title = 409, "duplicate", "Такий об'єкт уже існує"


class GoalExceeded(AppError):
    status, code, title = 409, "goal-exceeded", "Нових карток більше за ціль дня"


class DeckArchived(AppError):
    status, code, title = 409, "deck-archived", "Колода в архіві"


class NoCardSlots(AppError):
    status, code, title = 409, "no-card-slots", "Ліміт карток у колоді вичерпано"


class KeyReused(AppError):
    status, code, title = 409, "idempotency-key-reused", "Ключ ідемпотентності вже використано"


class Gone(AppError):
    status, code, title = 410, "gone", "Версію API вимкнено"


class Unavailable(AppError):
    status, code, title = 503, "unavailable", "Сервіс тимчасово недоступний"
    headers = {"Retry-After": "5"}
