import re
import sys
from pathlib import Path

# зведення сирих звітів locust: rps, p50/p95/p99, другий годинник і закон Літтла
for name in sys.argv[1:]:
    text = Path(f"{name}.txt").read_text(encoding="utf-8")
    # Aggregated: запити, відмови(..%) | Avg Min Max Med | req/s; [^|] переживає перенос рядка
    agg = re.search(r"Aggregated\s+(\d+)\s+(\d+)\([^|]*\|[^|]*\|\s+([\d.]+)", text)
    pct = re.findall(r"Aggregated\s+((?:\d+\s+){11}\d+)\s*$", text, re.M)[-1].split()
    srv = re.search(r"p50=([\d.]+) p95=([\d.]+) p99=([\d.]+)", text)
    assert agg and srv
    reqs, fails, rps = int(agg[1]), int(agg[2]), float(agg[3])
    p50, p95, p99 = int(pct[0]), int(pct[5]), int(pct[7])
    print(
        f"{name}: n={reqs} fails={fails} rps={rps:.2f} p50={p50} p95={p95} p99={p99} ms"
        f" | X-Process-Time p50={srv[1]} p95={srv[2]} p99={srv[3]}"
        f" | Little rps*p50={rps * p50 / 1000:.1f}"
    )
