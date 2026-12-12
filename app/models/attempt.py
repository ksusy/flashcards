from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (
        # NULL-ключі різні для PostgreSQL: спроби без ключа не конфліктують
        UniqueConstraint("user_id", "idempotency_key", name="uq_attempts_user_key"),
        CheckConstraint("response_ms >= 0", name="ck_attempts_response_ms_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"))
    correct: Mapped[bool]
    response_ms: Mapped[int]
    idempotency_key: Mapped[str | None] = mapped_column(String(100))
    answered_at: Mapped[datetime] = mapped_column(server_default=func.now())
