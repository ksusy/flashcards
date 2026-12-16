from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Card, Deck
from app.repositories.common import flush, owner_is
from app.schemas.card import CardQuery


class CardRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, deck_id: int, data: dict[str, Any]) -> Card:
        card = Card(deck_id=deck_id, **data)
        self.session.add(card)
        await flush(self.session)
        return card

    async def take_slot(self, deck_id: int, count: int = 1) -> bool:
        # перевірка й зменшення в одному UPDATE: паралельний запит чекає на блокування рядка
        # і бачить уже зменшене значення, тож останнє місце дістається одному
        stmt = (
            update(Deck)
            .where(Deck.id == deck_id, Deck.card_slots >= count)
            .values(card_slots=Deck.card_slots - count)
            .returning(Deck.id)
        )
        return await self.session.scalar(stmt) is not None

    async def get(self, card_id: int, owner_id: int | None) -> Card | None:
        # власник картки — власник її колоди
        stmt = (
            select(Card)
            .join(Card.deck)
            .where(Card.id == card_id, *owner_is(Deck.owner_id, owner_id))
        )
        return await self.session.scalar(stmt)

    async def page(self, owner_id: int | None, p: CardQuery) -> tuple[list[Card], int]:
        stmt = select(Card).join(Card.deck).where(*owner_is(Deck.owner_id, owner_id))
        if p.deck_id is not None:
            stmt = stmt.where(Card.deck_id == p.deck_id)
        total = await self.session.scalar(select(func.count()).select_from(stmt.subquery()))
        items = await self.session.scalars(stmt.order_by(Card.id).limit(p.limit).offset(p.offset))
        return list(items), total or 0

    async def update(self, card: Card, fields: dict[str, Any]) -> Card:
        for name, value in fields.items():
            setattr(card, name, value)
        await flush(self.session)
        return card

    async def delete(self, card_id: int, owner_id: int | None) -> None:
        mine = select(Deck.id).where(*owner_is(Deck.owner_id, owner_id))
        stmt = (
            delete(Card).where(Card.id == card_id, Card.deck_id.in_(mine)).returning(Card.deck_id)
        )
        deck_id = await self.session.scalar(stmt)
        if deck_id is not None:
            # місце повертається в тій самій транзакції, що й видалення
            slot_back = update(Deck).where(Deck.id == deck_id)
            await self.session.execute(slot_back.values(card_slots=Deck.card_slots + 1))

    async def add_many(self, deck_id: int, pairs: list[tuple[str, str]]) -> list[int]:
        # уже наявне питання пропускається: повторний запуск задачі не дублює карток
        rows = [{"deck_id": deck_id, "front": front, "back": back} for front, back in pairs]
        stmt = insert(Card).values(rows).on_conflict_do_nothing(constraint="uq_cards_deck_front")
        return list(await self.session.scalars(stmt.returning(Card.id)))
