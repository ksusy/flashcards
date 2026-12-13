import logging
from contextvars import ContextVar

# ідентифікатор випадку поточного запиту; ставить проміжний обробник request_id
request_id: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    # додає rid у кожен запис, і в журнал застосунку, і в журнал доступу uvicorn
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id.get()
        return True
