# експеримент ЛР8: по черзі псує рядок критичного шляху, ганяє pytest і повертає рядок назад
# запуск: uv run python -m scripts.mutate_check [номер_першого_випадку]
import re
import subprocess
import sys

# (назва, файл, [було], [стало]); багаторядкові шаблони — з \n, закінчення рядків нормалізуються
CASES = [
    (
        "1. межа: правило new_per_day <= daily_goal стало строгим",
        "app/schemas/deck.py",
        ["and new_per_day > daily_goal"],
        ["and new_per_day >= daily_goal"],
    ),
    (
        "2. умова власника: owner_is більше не додає where",
        "app/repositories/common.py",
        ["return [] if owner_id is None else [column == owner_id]"],
        ["return []"],
    ),
    (
        "3. commit: get_session без session.begin() (немає COMMIT)",
        "app/core/db.py",
        ["async with SessionFactory() as session, session.begin():"],
        ["async with SessionFactory() as session:"],
    ),
    (
        "4. схема відповіді: POST /decks/{id}/cards без -> CardPublic, повертає ORM-об'єкт",
        "app/api/cards.py",
        [
            ") -> CardPublic:\n    card = await cards.create(",
            "    return CardPublic.model_validate(card)\n\n\n",
        ],
        [
            "):  # type: ignore[no-untyped-def]\n    card = await cards.create(",
            "    return card\n\n\n",
        ],
    ),
]


def unescape(line: str) -> str:
    # pytest екранує не-ASCII в id параметрів
    return re.sub(r"\\u([0-9a-f]{4})", lambda m: chr(int(m.group(1), 16)), line)


def run(title: str, path: str, olds: list[str], news: list[str]) -> None:
    original = open(path, encoding="utf-8", newline="").read()
    newline = "\r\n" if "\r\n" in original else "\n"
    broken = original.replace("\r\n", "\n")
    for old, new in zip(olds, news, strict=True):
        assert broken.count(old) == 1, (path, old)
        broken = broken.replace(old, new)
    open(path, "w", encoding="utf-8", newline="").write(broken.replace("\n", newline))
    try:
        args = ["uv", "run", "pytest", "-q", "-p", "no:warnings", "-p", "no:randomly", "--tb=line"]
        out = subprocess.run(
            args, capture_output=True, text=True, encoding="utf-8"
        ).stdout.splitlines()
    finally:
        open(path, "w", encoding="utf-8", newline="").write(original)
    print(f"## {title}")
    for old, new in zip(olds, news, strict=True):
        print(f"{path}: `{' '.join(old.split())}` -> `{' '.join(new.split())}`")
    print("$ uv run pytest -q")
    print("\n".join(sorted({unescape(x)[:170] for x in out if x.startswith("FAILED")})))
    found = {
        unescape(x.split("tests", 1)[-1])[:200] for x in out if ".py:" in x and "FAILED" not in x
    }
    print("повідомлення:\n" + "\n".join(f"  tests{m}" for m in sorted(found)[:6]))
    print(out[-1] if out else "", end="\n\n")


if __name__ == "__main__":
    for case in CASES[int(sys.argv[1]) if len(sys.argv) > 1 else 0 :]:
        run(*case)
