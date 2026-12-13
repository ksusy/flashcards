from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response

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
from app.schemas.attempt import AttemptCreate, AttemptPublic, AttemptQuery
from app.schemas.common import Page

router = APIRouter(
    prefix="/attempts",
    tags=["attempts"],
    dependencies=[Depends(current_user)],
    responses=codes(401),
)


@router.post("", status_code=201, responses=codes(404, 409))
async def create_attempt(
    data: AttemptCreate,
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


@router.get("")
async def list_attempts(
    attempts: Attempts, scope: ReadScope, p: Annotated[AttemptQuery, Query()]
) -> Page[AttemptPublic]:
    return Page[AttemptPublic].of(*await attempts.page(scope, p), p)


@router.get("/{attempt_id}", responses=codes(404))
async def get_attempt(attempt_id: PathId, attempts: Attempts, scope: ReadScope) -> AttemptPublic:
    return AttemptPublic.model_validate(or_404(await attempts.get(attempt_id, scope), "спробу"))
