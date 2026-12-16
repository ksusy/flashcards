# чотири сигнали: трафік і помилки (лічильник), затримка (гістограма), насиченість (покажчик пулу)
from collections.abc import MutableMapping
from typing import Any

from prometheus_client import Counter, Gauge, Histogram

REQUESTS = Counter(
    "http_requests_total",
    "Запити за методом, шаблоном маршруту й кодом",
    ["method", "path", "status"],
)
# межі навколо виміряного в ЛР9: p95 14–37 мс, агрегат без кешу ~100 мс, каскадне видалення ~0.5 с;
# 10 с — верхня межа: довше клієнт уже не чекає (тайм-аут httpx за замовчуванням — 5 с)
LATENCY = Histogram(
    "http_request_duration_seconds",
    "Тривалість відповіді; успішні й невдалі окремо — відмова швидка й ховає аварію в середньому",
    ["method", "path", "outcome"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)
POOL_IN_USE = Gauge("db_pool_checked_out", "З'єднань пулу БД видано зараз (ліміт 15: 10 + 5)")


def observe(method: str, route: str, status: int, seconds: float) -> None:
    # мітка path — шаблон (/api/v1/decks/{deck_id}), а не сирий шлях: інакше серія на кожен id
    REQUESTS.labels(method, route, str(status)).inc()
    LATENCY.labels(method, route, "error" if status >= 500 else "ok").observe(seconds)


def route_template(scope: MutableMapping[str, Any]) -> str:
    # FastAPI кладе в scope маршрут включеного роутера без префікса (/decks/{deck_id}):
    # префікс — частина фактичного шляху перед підставленим шаблоном; невідомий шлях — "other"
    route = scope.get("route")
    if route is None:
        return "other"
    concrete = route.path_format.format(**scope.get("path_params", {}))
    path = str(scope["path"])
    prefix = path[: len(path) - len(concrete)] if path.endswith(concrete) else ""
    return prefix + str(route.path)
