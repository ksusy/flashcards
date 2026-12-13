from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.card import Card
    from app.models.user import User


# ліміт карток у колоді безкоштовного плану
CARD_SLOTS = 500


class Deck(Base):
    __tablename__ = "decks"
    __table_args__ = (
        CheckConstraint("new_per_day <= daily_goal", name="ck_decks_new_within_goal"),
        CheckConstraint("card_slots >= 0", name="ck_decks_card_slots_nonneg"),
        # назва унікальна у власника без огляду на регістр, як перевіряв сервіс у ЛР2
        Index("uq_decks_owner_title", "owner_id", text("lower(title)"), unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500), server_default="")
    daily_goal: Mapped[int]
    new_per_day: Mapped[int]
    # довільні налаштування клієнта (тема, голос озвучення); фільтрів по них немає
    settings: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    archived_at: Mapped[datetime | None]
    # скільки карток ще можна додати: ліміт 500 на колоду безкоштовного плану
    card_slots: Mapped[int] = mapped_column(server_default=str(CARD_SLOTS))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    owner: Mapped[User] = relationship(back_populates="decks", lazy="raise")
    cards: Mapped[list[Card]] = relationship(
        back_populates="deck", lazy="raise", passive_deletes=True
    )

    @property
    def archived(self) -> bool:
        return self.archived_at is not None
