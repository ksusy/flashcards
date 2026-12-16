# операції, що обіцяють клієнту лише успіх і 422, та маршрути без description чи схеми відповіді
# запуск: uv run python -m scripts.spec_audit [spec.json]
import json
import sys

spec = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "spec.json", encoding="utf-8"))
ops = [(p, m, o) for p, item in spec["paths"].items() for m, o in item.items()]
print("операцій:", len(ops))
print(
    "лише 200/201/422:",
    [f"{m.upper()} {p}" for p, m, o in ops if set(o["responses"]) <= {"200", "201", "422"}],
)
print("без description:", [o["operationId"] for p, m, o in ops if not o.get("description")])
ok = [
    r
    for _, _, o in ops
    for code, r in o["responses"].items()
    if code.startswith("2") and code != "204"
]
print("успіх без схеми:", sum(1 for r in ok if "content" not in r))
