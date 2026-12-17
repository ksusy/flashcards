from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import (
    Cards,
    CurrentUser,
    Decks,
    PathId,
    ReadScope,
    codes,
    current_user,
    foreign_404,
    or_404,
)
from app.clients.dictionary import Dictionary, get_dictionary
from app.core.errors import EmptyUpdate
from app.schemas.card import CardCreate, CardPublic, CardQuery, CardUpdate, Definition
from app.schemas.common import Page, PageQuery

router = APIRouter(tags=["cards"], dependencies=[Depends(current_user)], responses=codes(401))


@router.post(
    "/decks/{deck_id}/cards",
    status_code=201,
    summary="Додати картку в колоду",
    description=(
        "`front` унікальний у колоді (409 `duplicate`). В архівну колоду — 409 `deck-"
        "archived`; коли `card_slots` колоди дорівнює 0 — 409 `no-card-slots`. Location — "
        "канонічна `/cards/{id}`."
    ),
    responses=codes(404, 409),
)
async def create_in_deck(
    deck_id: PathId,
    data: CardCreate,
    decks: Decks,
    cards: Cards,
    user: CurrentUser,
    response: Response,
) -> CardPublic:
    card = await cards.create(or_404(await decks.get(deck_id, user.id), "колоду"), data)
    response.headers["Location"] = f"/api/v1/cards/{card.id}"
    return CardPublic.model_validate(card)


@router.get(
    "/decks/{deck_id}/cards",
    summary="Картки колоди",
    description=("Той самий набір, що й `GET /cards?deck_id=`; порядок — за `id`."),
    responses=codes(404),
)
async def list_in_deck(
    deck_id: PathId, decks: Decks, cards: Cards, scope: ReadScope, p: Annotated[PageQuery, Query()]
) -> Page[CardPublic]:
    or_404(await decks.get(deck_id, scope), "колоду")
    query = CardQuery(deck_id=deck_id, limit=p.limit, offset=p.offset)
    return Page[CardPublic].of(*await cards.page(scope, query), query)


@router.get(
    "/cards",
    summary="Усі мої картки",
    description=(
        "Картки всіх власних колод (модератору й адміну — усі), фільтр `deck_id`; порядок — "
        "за `id`."
    ),
)
async def list_all(
    cards: Cards, scope: ReadScope, p: Annotated[CardQuery, Query()]
) -> Page[CardPublic]:
    return Page[CardPublic].of(*await cards.page(scope, p), p)


@router.get(
    "/cards/{card_id}",
    summary="Картка за id",
    description="Власник картки — власник її колоди; чужа — 404.",
    responses=codes(404),
)
async def read(card_id: PathId, cards: Cards, scope: ReadScope) -> CardPublic:
    return CardPublic.model_validate(or_404(await cards.get(card_id, scope), "картку"))


@router.patch(
    "/cards/{card_id}",
    summary="Змінити картку",
    description=(
        "Лише надіслані поля. У архівній колоді — 409 `deck-archived`; дубль `front` — 409 "
        "`duplicate`."
    ),
    responses=codes(400, 404, 409),
)
async def update(
    card_id: PathId, data: CardUpdate, cards: Cards, decks: Decks, user: CurrentUser
) -> CardPublic:
    fields = data.model_dump(exclude_unset=True)
    if not fields:
        raise EmptyUpdate("PATCH без жодного поля нічого не змінює")
    card = or_404(await cards.get(card_id, user.id), "картку")
    deck = or_404(await decks.get(card.deck_id, user.id), "колоду")
    return CardPublic.model_validate(await cards.update(card, deck, fields))


@router.delete(
    "/cards/{card_id}",
    status_code=204,
    response_class=Response,
    responses=codes(404),
    summary="Видалити картку",
    description=(
        "Повертає місце в `card_slots` колоди. Дозволено й в архівній колоді. "
        "Повтор — 204, чужа — 404."
    ),
)
async def remove(card_id: PathId, cards: Cards, user: CurrentUser) -> None:
    await cards.delete(card_id, user.id)
    foreign_404(await cards.get(card_id, None), "картку")


@router.get(
    "/cards/{card_id}/definition",
    summary="Визначення слова з картки",
    description=(
        "Шукає `front` картки в зовнішньому словнику англійської (dictionaryapi.dev). "
        "Слова немає — "
        "`definition: null`. Словник не відповів за 3 с — 503 `unavailable` з `Retry-After`."
    ),
    responses=codes(404, 503),
)
async def definition(
    card_id: PathId,
    cards: Cards,
    scope: ReadScope,
    dictionary: Annotated[Dictionary, Depends(get_dictionary)],
) -> Definition:
    card = or_404(await cards.get(card_id, scope), "картку")
    return Definition(word=card.front, definition=await dictionary.define(card.front))
