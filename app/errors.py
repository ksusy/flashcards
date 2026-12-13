from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from app.core.config import settings
from app.core.errors import AppError

# єдине місце, де згадано тип вмісту помилки
MEDIA_TYPE = "application/problem+json"
# опис тіла помилки в специфікації: схему Problem додає main.openapi
PROBLEM_CONTENT = {MEDIA_TYPE: {"schema": {"$ref": "#/components/schemas/Problem"}}}


class Problem(BaseModel):
    # п'ять полів RFC 9457; власні поля лягають поруч на верхній рівень, тому extra="allow"
    model_config = ConfigDict(extra="allow")

    type: str = "about:blank"
    title: str
    status: int
    detail: str = ""
    instance: str = ""


def case_id(request: Request) -> str:
    # ставить проміжний обробник request_id у main.py
    return str(getattr(request.state, "request_id", ""))


def case_uri(request: Request) -> str:
    return f"urn:flashcards:case:{case_id(request)}"


def problem(
    request: Request, status: int, headers: dict[str, str] | None = None, **fields: Any
) -> JSONResponse:
    body = Problem(status=status, instance=case_uri(request), **fields)
    # X-Request-ID і тут: відповідь обробника Exception не проходить через проміжні обробники
    headers = {**(headers or {}), "X-Request-ID": case_id(request)}
    return JSONResponse(body.model_dump(mode="json"), status, headers, media_type=MEDIA_TYPE)


def app_error(request: Request, error: AppError) -> JSONResponse:
    # повну адресу type складає обробник: базова адреса — налаштування, клас знає лише хвіст
    kind = f"{settings.errors_base_uri}/{error.code}"
    fields = {"type": kind, "title": error.title, "detail": error.detail, **error.extra}
    return problem(request, error.status, error.headers, **fields)
