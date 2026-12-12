import sys
import time

import httpx

# канарка: раз на секунду /health, друкує час відповіді в мс
seconds = int(sys.argv[1])
with httpx.Client(base_url="http://127.0.0.1:8000") as client:
    for i in range(seconds):
        start = time.perf_counter()
        client.get("/health", timeout=30)
        print(f"{i:3d}s /health {(time.perf_counter() - start) * 1000:.1f} ms", flush=True)
        time.sleep(max(0.0, 1 - (time.perf_counter() - start)))
