#!/bin/bash
# run from reports/lab02/evidence against a fresh server on :8001
run(){ echo "\$ $1"; eval "$1"; echo; echo; }
J='-H "Content-Type: application/json"'
U=localhost:8001
{
run "curl -s -i -X POST $U/api/v1/decks -H \"X-User-Id: 2\" $J -d '{\"title\":\"Іспанська A1\",\"description\":\"Дієслова\",\"daily_goal\":30,\"new_per_day\":5}'"
run "curl -s -i $U/api/v1/decks/1 -H \"X-User-Id: 2\""
} > create_201.txt
{
run "curl -s -i -X POST $U/api/v1/decks -H \"X-User-Id: 2\" $J -d '{\"title\":\"   \",\"daily_goal\":0,\"new_per_day\":101,\"owner_id\":1}'"
run "curl -s -i \"$U/api/v1/decks?limit=0\" -H \"X-User-Id: 2\""
} > bounds_422.txt
{
run "curl -s -i -X PATCH $U/api/v1/decks/1 -H \"X-User-Id: 2\" $J -d '{\"daily_goal\":50}'"
run "curl -s -i $U/api/v1/decks/1 -H \"X-User-Id: 2\""
} > patch_200.txt
{
run "curl -s -i -X PATCH $U/api/v1/decks/1 -H \"X-User-Id: 2\" $J -d '{}'"
run "curl -s -i -X PATCH $U/api/v1/decks/1 -H \"X-User-Id: 2\" $J -d '{\"title\":null}'"
run "curl -s -i -X PATCH $U/api/v1/decks/1 -H \"X-User-Id: 2\" $J -d '{\"daily_goal\":3}'"
run "curl -s -i -X POST $U/api/v1/decks -H \"X-User-Id: 2\" $J -d '{\"title\":\"іспанська a1\"}'"
run "curl -s -i $U/api/v1/decks -H \"X-User-Id: abc\""
run "curl -s -i $U/api/v1/decks -H \"X-User-Id: 99\""
run "curl -s -i $U/api/v1/decks"
} > error_codes.txt
{
run "curl -s -i -X POST $U/api/v1/decks/1/cards -H \"X-User-Id: 2\" $J -d '{\"front\":\"  to run \",\"back\":\"бігти\"}'"
run "curl -s -i -X POST $U/api/v1/decks/1/cards -H \"X-User-Id: 2\" $J -d '{\"front\":\"to eat\",\"back\":\"їсти\"}'"
run "curl -s -i \"$U/api/v1/decks/1/cards?limit=10\" -H \"X-User-Id: 2\""
run "curl -s -i $U/api/v1/cards/1 -H \"X-User-Id: 2\""
} > cards.txt
{
run "curl -s -i -X DELETE $U/api/v1/admin/cards/1"
run "curl -s -i -X DELETE $U/api/v1/admin/cards/1 -H \"X-User-Id: 2\""
run "curl -s -i -X DELETE $U/api/v1/admin/cards/1 -H \"X-User-Id: 1\""
run "curl -s -i $U/api/v1/cards/1 -H \"X-User-Id: 2\""
} > admin_router.txt
{
run "curl -s -i -X DELETE $U/api/v1/decks/1 -H \"X-User-Id: 2\""
run "curl -s -i $U/api/v1/decks/1 -H \"X-User-Id: 2\""
echo '# картка 2 належала колоді 1: видалена разом із нею'
run "curl -s -i $U/api/v1/cards/2 -H \"X-User-Id: 2\""
} > delete_204_404.txt
{
echo '# межа ЛР2: власника колоди не перевіряє ніхто (з’явиться разом з автентифікацією в ЛР5)'
run "curl -s -i -X POST $U/api/v1/decks -H \"X-User-Id: 2\" $J -d '{\"title\":\"Колода Ann\"}'"
run "curl -s -i $U/api/v1/decks/2 -H \"X-User-Id: 3\""
} > known_limits.txt
