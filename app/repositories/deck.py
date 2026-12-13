from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Card, Deck
from app.repositories.common import flush, owner_is
from app.schemas.deck import DeckQuery

# білий список сортувань: клієнт обирає ключ, а не колонку
SORTS = {"title": func.lower(Deck.title), "created_at": Deck.created_at}


class DeckRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, owner_id: int, data: dict[str, Any]) -> Deck:
        deck = Deck(owner_id=owner_id, **data)
        self.session.add(deck)
        await flush(self.session)  # id для Location; дубль назви падає тут, а не після відповіді
        return deck

    async def get(self, deck_id: int, owner_id: int | None) -> Deck | None:
        # чужа колода не відрізняється від відсутньої: обидві дають None, далі 404
        stmt = select(Deck).where(Deck.id == deck_id, *owner_is(Deck.owner_id, owner_id))
        return await self.session.scalar(stmt)

    async def page(self, owner_id: int | None, p: DeckQuery) -> tuple[list[tuple[Deck, int]], int]:
        where = owner_is(Deck.owner_id, owner_id)
        if p.q:
            where.append(Deck.title.icontains(p.q, autoescape=True))
        if p.archived is not None:
            where.append(
                Deck.archived_at.is_not(None) if p.archived else Deck.archived_at.is_(None)
            )
        if p.created_after:
            where.append(Deck.created_at > p.created_after)
        col = SORTS[p.sort.lstrip("-")]
        # id у хвості: стабільний порядок для однакових значень
        order = (col.desc(), Deck.id.desc()) if p.sort.startswith("-") else (col, Deck.id)
        total = await self.session.scalar(select(func.count()).select_from(Deck).where(*where))
        # потрібне лише число карток: агрегат у тому самому запиті, а не запит на колоду;
        # outerjoin, бо з join колоди без карток зникли б зі сторінки
        stmt = (
            select(Deck, func.count(Card.id))
            .outerjoin(Card, Card.deck_id == Deck.id)
            .where(*where)
            .group_by(Deck.id)
            .order_by(*order)
            .limit(p.limit)
            .offset(p.offset)
        )
        rows = [(deck, count) for deck, count in await self.session.execute(stmt)]
        return rows, total or 0

    async def update(self, deck: Deck, fields: dict[str, Any]) -> Deck:
        if "archived" in fields:
            # момент архівації ставить база: один годинник для всіх процесів
            fields["archived_at"] = func.now() if fields.pop("archived") else None
        for name, value in fields.items():
            setattr(deck, name, value)
        await flush(self.session)
        await self.session.refresh(deck)  # archived_at з бази, а не SQL-вираз
        return deck

    async def delete(self, deck_id: int, owner_id: int | None) -> None:
        # owner_id=None — модерація: будь-яка колода; картки видаляє ON DELETE CASCADE
        await self.session.execute(
            delete(Deck).where(Deck.id == deck_id, *owner_is(Deck.owner_id, owner_id))
        )
