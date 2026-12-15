from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.deck import DeckRepo
from app.schemas.deck import DeckCreate, DeckQuery
from tests.conftest import IDS


# репозиторій без HTTP: лише сесія й запити
async def test_deck_page_sees_only_owner_and_sorts(session: AsyncSession) -> None:
    repo = DeckRepo(session)
    ann, bob = IDS["ann@example.com"], IDS["bob@example.com"]
    async with session.begin():
        for owner, title in ((ann, "b"), (ann, "A"), (bob, "c")):
            await repo.add(owner, DeckCreate(title=title).model_dump())
        rows, total = await repo.page(ann, DeckQuery(sort="title"))
    assert total == 2
    assert [deck.title for deck, _ in rows] == ["A", "b"]
