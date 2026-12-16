# журнал для машини: один рядок JSON на запис у stdout, стабільний ключ події, дані окремими полями
import logging
import sys
from contextvars import ContextVar
from typing import Any

import structlog

# ідентифікатор випадку поточного запиту; ставить і відкочує проміжний обробник observe у main.py
request_id: ContextVar[str] = ContextVar("request_id", default="-")

# чутливі поля вирізає обробник, а не дисципліна автора кожного запису
HIDE = {
    "password",
    "pw_hash",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "jwt_secret",
    "llm_api_key",
    "metrics_token",
}


def censor(_: Any, __: str, event: dict[str, Any]) -> dict[str, Any]:
    # на будь-якій глибині: секрет найчастіше лежить у вкладеному payload
    for key, value in event.items():
        if key.lower() in HIDE:
            event[key] = "***"
        elif isinstance(value, dict):
            censor(_, __, value)
    return event


def add_request_id(_: Any, __: str, event: dict[str, Any]) -> dict[str, Any]:
    # явно переданий request_id (обробник 500 після reset) не перезаписуємо
    event.setdefault("request_id", request_id.get())
    return event


SHARED: list[Any] = [
    add_request_id,
    structlog.stdlib.add_log_level,
    structlog.processors.TimeStamper(fmt="iso", utc=True),
    censor,
]


def configure_logging(level: str) -> None:
    structlog.configure(
        processors=[*SHARED, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    # записи бібліотек (uvicorn, SQLAlchemy, dramatiq) проходять той самий ланцюжок
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=SHARED,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    logging.root.handlers = [handler]
    logging.root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).handlers, logging.getLogger(name).propagate = [], True
    # рядок доступу uvicorn — текст без полів; замість нього request_finished з observe
    logging.getLogger("uvicorn.access").disabled = True
