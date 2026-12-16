# кеш статистики навчання в Redis; кеш — оптимізація: недоступний Redis не ламає відповідь
import json
import random
from typing import Any

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings

log = structlog.get_logger()
# один клієнт із пулом на процес; з'єднання відкривається при першому зверненні
redis = Redis.from_url(settings.redis_url, decode_responses=True)

TTL = 60  # статистика навчання може відставати на хвилину: нові відповіді все одно скидають ключ
VERSION = "v1"  # зміна формату значення — нова версія, старі ключі просто вигорять за TTL


def stats_key(user_id: int) -> str:
    # ідентифікатор користувача в ключі: статистика персональна
    return f"stats:{VERSION}:{user_id}"


class StatsCache:
    async def get(self, user_id: int) -> list[dict[str, Any]] | None:
        try:
            raw = await redis.get(stats_key(user_id))
            await redis.incr("cache:stats:hits" if raw else "cache:stats:misses")
        except RedisError as exc:
            log.warning("cache_unavailable", error=repr(exc))
            return None
        return json.loads(raw) if raw else None

    async def put(self, user_id: int, rows: list[dict[str, Any]]) -> None:
        # випадкова складова TTL: ключі, покладені разом, не вигоряють разом (навала на базу)
        try:
            await redis.set(stats_key(user_id), json.dumps(rows), ex=TTL + random.randint(0, 10))
        except RedisError as exc:
            log.warning("cache_unavailable", error=repr(exc))

    async def drop(self, user_id: int) -> None:
        # видалення, а не перезапис: перезапис гониться з читанням і кладе старе значення
        try:
            await redis.delete(stats_key(user_id))
        except RedisError as exc:
            log.warning("cache_unavailable", error=repr(exc))
