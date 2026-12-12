import re
from pathlib import Path

from app.main import app

# звірка docs/api-contract.md з кодами OpenAPI; запуск: uv run python -m scripts.contract_check
table: dict[tuple[str, str], set[str]] = {}
for line in Path("docs/api-contract.md").read_text(encoding="utf-8").splitlines():
    cells = [c.strip() for c in line.split("|")[1:-1]]
    if len(cells) == 7 and cells[0].startswith("/"):
        codes = set(re.findall(r"\d{3}", cells[4] + " " + cells[5]))
        table[(cells[1], "/api/v1" + cells[0])] = codes

spec = {
    (m.upper(), p): set(op["responses"])
    for p, ops in app.openapi()["paths"].items()
    for m, op in ops.items()
    if p.startswith("/api/v1")
}
for key in sorted(spec.keys() | table.keys(), key=lambda k: (k[1], k[0])):
    got, want = sorted(spec.get(key, [])), sorted(table.get(key, []))
    print(f"{'ok' if got == want else 'DIFF':4} {key[0]:6} {key[1]:34} spec={got} table={want}")
