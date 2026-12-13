# час однієї перевірки пароля для кількох параметрів Argon2id
# запуск: uv run python -m scripts.argon2_calibrate
import statistics
import time

from argon2 import PasswordHasher

CANDIDATES = [(65536, 3), (65536, 2), (47104, 2), (19456, 2)]  # (memory_cost KiB, time_cost)


def median_ms(ph: PasswordHasher, runs: int = 15) -> float:
    stored = ph.hash("correct horse battery")
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        ph.verify(stored, "correct horse battery")
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


if __name__ == "__main__":
    for memory, rounds in CANDIDATES:
        ph = PasswordHasher(time_cost=rounds, memory_cost=memory, parallelism=1)
        print(f"memory_cost={memory} time_cost={rounds} parallelism=1: {median_ms(ph):.1f} ms")
