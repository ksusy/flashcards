from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.deck import DeckRepo
from app.schemas.deck import DeckCreate, DeckQuery


# репозиторій без HTTP: лише сесія й запити
async def test_deck_page_sees_only_owner_and_sorts(session: AsyncSession) -> None:
    repo = DeckRepo(session)
    async with session.begin():
        for owner, title in ((2, "b"), (2, "A"), (3, "c")):
            await repo.add(owner, DeckCreate(title=title).model_dump())
        rows, total = await repo.page(2, DeckQuery(sort="title"))
    assert total == 2
    assert [deck.title for deck, _ in rows] == ["A", "b"]
