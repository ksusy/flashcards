# профіль маршруту: N послідовних запитів, процентилі X-Process-Time і X-SQL-Count
# запуск (сервер на :8000):
#   uv run python -m scripts.bench --path /api/v1/attempts --user <пошта> --password <пароль>
import argparse
import statistics

import httpx


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1)))]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", required=True)
    parser.add_argument("--n", type=int, default=200)
    parser.add_argument("--user", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--method", default="GET")
    args = parser.parse_args()
    with httpx.Client(base_url="http://localhost:8000", timeout=60) as c:
        form = {"username": args.user, "password": args.password}
        token = c.post("/api/v1/auth/token", data=form).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        c.request(args.method, args.path, headers=headers)  # прогрів пулу й кешу планів
        times, sqls, codes = [], [], set()
        for _ in range(args.n):
            r = c.request(args.method, args.path, headers=headers)
            times.append(float(r.headers["x-process-time"]))
            sqls.append(int(r.headers.get("x-sql-count", "-1")))
            codes.add(r.status_code)
    mean = statistics.mean(times)
    print(f"{args.method} {args.path}  n={args.n}  коди={sorted(codes)}")
    p50, p95 = percentile(times, 50), percentile(times, 95)
    print(f"  p50={p50:.1f} мс  p95={p95:.1f} мс  середнє={mean:.1f} мс")
    print(f"  SQL на запит: {sorted(set(sqls))}")


if __name__ == "__main__":
    main()
