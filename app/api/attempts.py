from typing import Annotated

from fastapi import APIRouter, Body, Depends, Header, Query, Response

from app.api.deps import (
    Attempts,
    Cards,
    CurrentUser,
    Decks,
    PathId,
    ReadScope,
    codes,
    current_user,
    or_404,
)
from app.schemas.attempt import AttemptCreate, AttemptPublic, AttemptQuery, DeckStats
from app.schemas.common import Page

ANSWER_EXAMPLES = {
    "correct": {
        "summary": "Правильна відповідь за 2.3 с",
        "value": {"card_id": 1, "correct": True, "response_ms": 2300},
    },
    "wrong": {
        "summary": "Помилка після довгого роздуму",
        "value": {"card_id": 1, "correct": False, "response_ms": 15000},
    },
}

router = APIRouter(
    prefix="/attempts",
    tags=["attempts"],
    dependencies=[Depends(current_user)],
    responses=codes(401),
)


@router.post(
    "",
    status_code=201,
    summary="Записати відповідь на картку",
    description=(
        "`answered_at` ставить сервер. З заголовком `Idempotency-Key` повтор повертає ту саму"
        " спробу (той самий `id`, 201); той самий ключ з іншим тілом — 409 `idempotency-key-"
        "reused`. Картка в архівній колоді — 409 `deck-archived`; чужа картка — 404."
    ),
    responses=codes(404, 409),
)
async def create(
    data: Annotated[AttemptCreate, Body(openapi_examples=ANSWER_EXAMPLES)],
    attempts: Attempts,
    cards: Cards,
    decks: Decks,
    user: CurrentUser,
    response: Response,
    idempotency_key: Annotated[str | None, Header(min_length=1, max_length=100)] = None,
) -> AttemptPublic:
    card = or_404(await cards.get(data.card_id, user.id), "картку")
    deck = or_404(await decks.get(card.deck_id, user.id), "колоду")
    attempt = await attempts.create(user.id, deck, data, idempotency_key)
    response.headers["Location"] = f"/api/v1/attempts/{attempt.id}"
    return AttemptPublic.model_validate(attempt)


@router.get(
    "",
    summary="Журнал спроб",
    description=("Новіші спершу (`answered_at`, потім `id`). Фільтри `card_id` і `correct`."),
)
async def list_all(
    attempts: Attempts, scope: ReadScope, p: Annotated[AttemptQuery, Query()]
) -> Page[AttemptPublic]:
    return Page[AttemptPublic].of(*await attempts.page(scope, p), p)


@router.get(
    "/{attempt_id}",
    summary="Спроба за id",
    description="Лише власна спроба; модератор і адмін читають будь-яку.",
    responses=codes(404),
)
async def read(attempt_id: PathId, attempts: Attempts, scope: ReadScope) -> AttemptPublic:
    return AttemptPublic.model_validate(or_404(await attempts.get(attempt_id, scope), "спробу"))


stats_router = APIRouter(
    prefix="/stats", tags=["attempts"], dependencies=[Depends(current_user)], responses=codes(401)
)


@stats_router.get(
    "",
    summary="Статистика навчання по колодах",
    description="Для кожної колоди, на картки якої є відповіді: кількість відповідей, частка "
    "правильних і середній час. Рахується по всьому журналу поточного користувача.",
)
async def stats(attempts: Attempts, user: CurrentUser) -> list[DeckStats]:
    return [DeckStats.model_validate(row) for row in await attempts.stats(user.id)]
