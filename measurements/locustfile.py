import statistics
from collections import Counter
from typing import Any

from locust import FastHttpUser, constant, events, task

server_ms: list[float] = []  # другий годинник: X-Process-Time з відповідей
status_codes: Counter[int] = Counter()


@events.request.add_listener  # type: ignore[untyped-decorator]
def keep_server_time(response: Any, **_: Any) -> None:
    status_codes[response.status_code] += 1
    if response is not None and "X-Process-Time" in response.headers:
        server_ms.append(float(response.headers["X-Process-Time"]))


@events.quitting.add_listener  # type: ignore[untyped-decorator]
def print_server_time(**_: Any) -> None:
    q = statistics.quantiles(server_ms, n=100)
    print(f"Status codes: {dict(status_codes)}")
    print(f"X-Process-Time ms: n={len(server_ms)} p50={q[49]:.1f} p95={q[94]:.1f} p99={q[98]:.1f}")


class Base(FastHttpUser):
    abstract = True
    wait_time = constant(0)  # замкнена схема: наступний запит одразу після відповіді


class SyncUser(Base):
    @task
    def hit(self) -> None:
        self.client.get("/sync")


class AsyncUser(Base):
    @task
    def hit(self) -> None:
        self.client.get("/async")


class HashUser(Base):
    @task
    def hit(self) -> None:
        self.client.get("/hash?text=card", name="/hash")


class HashThreadUser(Base):
    @task
    def hit(self) -> None:
        self.client.get("/hash-thread?text=card", name="/hash-thread")
