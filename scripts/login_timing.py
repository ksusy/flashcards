# час відповіді POST /auth/token з невірним паролем: існуюча й неіснуюча пошта
# запуск (сервер на :8000): uv run python -m scripts.login_timing
import asyncio
import statistics
import time

import httpx

API = "http://localhost:8000/api/v1/auth"
KNOWN = "timing@example.com"
RUNS = 20


async def timed(c: httpx.AsyncClient, email: str) -> tuple[float, bytes]:
    start = time.perf_counter()
    r = await c.post("/token", data={"username": email, "password": "wrong-password"})
    return (time.perf_counter() - start) * 1000, r.content


async def main() -> None:
    async with httpx.AsyncClient(base_url=API) as c:
        await c.post("/register", json={"email": KNOWN, "password": "timing-password"})
        times: dict[str, list[float]] = {KNOWN: [], "nobody@example.com": []}
        bodies = set()
        for _ in range(RUNS):  # по черзі, щоб фонове навантаження діяло на обидві однаково
            for email in times:
                ms, body = await timed(c, email)
                times[email].append(ms)
                bodies.add(body)
    for email, samples in times.items():
        median = statistics.median(samples)
        low, high = min(samples), max(samples)
        print(f"{email:22} медіана {median:6.1f} мс  min {low:6.1f}  max {high:6.1f}")
    print(f"різних тіл відповіді: {len(bodies)}  ({bodies.pop().decode()})")


if __name__ == "__main__":
    asyncio.run(main())
