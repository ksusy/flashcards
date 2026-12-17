import ast, inspect, re, sys, textwrap
sys.path.insert(0, ".")
from fastapi.routing import APIRoute
from app.api import admin, attempts, cards, decks

VERBS = {"get","create","update","delete","remove","add","archive","set","list","fetch","post","put","patch"}
routes = [r for m in (decks, cards, attempts, admin) for r in m.router.routes if isinstance(r, APIRoute)]
for r in routes: r.path = "/api/v1" + r.path if not r.path.startswith("/api") else r.path
bad = []
for r in routes:
    for seg in r.path.strip("/").split("/"):
        if seg.startswith("{"): continue
        if not re.fullmatch(r"[a-z][a-z0-9]*(-[a-z0-9]+)*", seg) or seg in VERBS: bad.append((r.path, seg))
cols = sorted({s for r in routes for s in r.path.split("/") if s and not s.startswith("{") and s not in ("api","v1","admin")})
print("1. Сегменти шляхів (колекції):", ", ".join(cols))
print("   сегментів з дієсловом, верхнім регістром чи підкресленням:", len(bad), bad)
print("   колекції в множині:", all(c.endswith("s") for c in cols))
print()
print("2. Глибина вкладення (кількість параметрів шляху):")
for r in sorted(routes, key=lambda r: r.path):
    print(f"   {r.path:34} параметрів шляху: {len(re.findall(r'[{]', r.path))}")
print()
print("3. Кожен параметр шляху згаданий у тілі обробника (інакше рівень вкладення зайвий):")
for r in sorted(routes, key=lambda r: (r.path, sorted(r.methods))):
    params = [p.strip() for p in re.findall(r"\{(\w+)\}", r.path)]
    src = textwrap.dedent(inspect.getsource(r.endpoint))
    fn = ast.parse(src).body[0]
    used = {n.id for st in fn.body for n in ast.walk(st) if isinstance(n, ast.Name)}
    miss = [p for p in params if p not in used]
    print(f"   {sorted(r.methods)[0]:6} {r.path:34} {r.endpoint.__name__:18} не використано: {miss}")
