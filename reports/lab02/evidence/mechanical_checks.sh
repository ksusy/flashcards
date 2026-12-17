#!/bin/bash
# механічні перевірки контракту; запуск з кореня репозиторію: bash reports/lab02/evidence/mechanical_checks.sh
run(){ echo "\$ $1"; out=$(eval "$1"); echo "${out:-(нічого)}"; echo; }
run "curl -s localhost:8001/openapi.json | python -c \"import json,sys; print(json.load(sys.stdin) == json.load(open('docs/openapi.json', encoding='utf-8')))\""
for k in minimum maximum maxLength minLength examples; do
  run "grep -o '\"$k\"' docs/openapi.json | wc -l"
done
run "grep -n '@app\.' app/main.py | grep -v middleware"
run "grep -rnE -- '-> (dict|Any)' app/api/"
run "grep -rn 'Settings()\|Store(\|DeckRepo(\|CardRepo(\|os.environ' app/api/"
run "grep -rn 'HTTPException' app/services app/repositories"
run "grep -rn 'request.body()' app/"
run "grep -rnE 'if .*raise HTTPException\(422' app/api/"
echo '# вхідна і вихідна схема, коди відповідей і теги кожного маршруту (з docs/openapi.json)'
python - <<'EOF'
import json

spec = json.load(open("docs/openapi.json", encoding="utf-8"))


def name(schema: dict) -> str:
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[1]
    if schema.get("type") == "array":
        return f"list[{name(schema['items'])}]"
    return "-"


for path, ops in sorted(spec["paths"].items()):
    for method, op in ops.items():
        body = op.get("requestBody", {}).get("content", {}).get("application/json", {})
        ok = next(c for c in op["responses"] if c.startswith("2"))
        out = op["responses"][ok].get("content", {}).get("application/json", {})
        params = ",".join(f"{p['name']}:{p['in']}" for p in op.get("parameters", [])) or "-"
        codes = ",".join(op["responses"])
        print(
            f"{method.upper():6} {path:36} {ok}  in={name(body.get('schema', {}))}"
            f"  out={name(out.get('schema', {}))}  params={params}"
            f"  codes={codes}  tags={','.join(op.get('tags', []))}"
        )

print("\n# DeckUpdate в OpenAPI: які типи дозволено для кожного поля")
for field, schema in spec["components"]["schemas"]["DeckUpdate"]["properties"].items():
    print(field, [s.get("type") for s in schema["anyOf"]])
EOF
