from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Enum, String, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.deck import Deck


class Role(StrEnum):
    user = "user"  # власні колоди, картки, спроби
    moderator = "moderator"  # працівник: читає все для модерації, чуже не змінює
    admin = "admin"  # вилучає будь-яку колоду чи картку


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'moderator', 'admin')", name="ck_users_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    # рядок Argon2id містить алгоритм, параметри й сіль: окрема колонка salt не потрібна
    pw_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(
        Enum(Role, native_enum=False, length=20), server_default=Role.user.value
    )
    is_active: Mapped[bool] = mapped_column(server_default=true())
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    decks: Mapped[list[Deck]] = relationship(
        back_populates="owner", lazy="raise", passive_deletes=True
    )
