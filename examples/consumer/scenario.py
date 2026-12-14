# приймальний сценарій ЛР7 на згенерованому клієнті: вхід -> колода -> картка -> відповідь -> журнал
# запуск у чистому проєкті: uv run python scenario.py http://localhost:8000
import secrets
import sys
import uuid

from flashcards_client import AuthenticatedClient, Client
from flashcards_client.api.attempts import attempts_create, attempts_list_all
from flashcards_client.api.auth import auth_login, auth_register
from flashcards_client.api.cards import cards_create_in_deck
from flashcards_client.api.decks_v2 import decks_v2_create
from flashcards_client.models import (
    AttemptCreate,
    BodyAuthLogin,
    CardCreate,
    DeckCreateV2,
    Limits,
    Register,
)
from sdk import ConflictError, call

base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
email, password = f"reader-{secrets.token_hex(3)}@example.com", "correct horse battery"

anonymous = Client(base_url=base)
user = call(
    auth_register.sync_detailed, client=anonymous, body=Register(email=email, password=password)
)
print("1. зареєстровано:", user.email, "роль", user.role.value)
pair = call(
    auth_login.sync_detailed,
    client=anonymous,
    body=BodyAuthLogin(username=email, password=password),
)
print("2. вхід: token_type", pair.token_type, "expires_in", pair.expires_in)

api = AuthenticatedClient(base_url=base, token=pair.access_token)
deck = call(
    decks_v2_create.sync_detailed,
    client=api,
    body=DeckCreateV2(title="Іспанська A1", limits=Limits(daily_goal=30, new_per_day=5)),
)
print(
    "3. колода:",
    deck.id,
    deck.title,
    "ліміти",
    deck.limits.daily_goal,
    "/",
    deck.limits.new_per_day,
    "місць",
    deck.card_slots,
)
card = call(
    cards_create_in_deck.sync_detailed,
    deck.id,
    client=api,
    body=CardCreate(front="correr", back="бігти"),
)
print("4. картка:", card.id, card.front, "->", card.back)
try:
    call(
        cards_create_in_deck.sync_detailed,
        deck.id,
        client=api,
        body=CardCreate(front="correr", back="інше"),
    )
except ConflictError as exc:
    print("5. дубль картки -> ConflictError:", exc)

key = str(uuid.uuid4())
answer = AttemptCreate(card_id=card.id, correct=True, response_ms=2300)
first = call(attempts_create.sync_detailed, client=api, body=answer, idempotency_key=key)
again = call(attempts_create.sync_detailed, client=api, body=answer, idempotency_key=key)
print("6. відповідь:", first.id, "повтор з тим самим Idempotency-Key ->", again.id)
log = call(attempts_list_all.sync_detailed, client=api)
print(
    "7. журнал спроб: total", log.total, [(a.card_id, a.correct, a.response_ms) for a in log.items]
)
