# імпорт усіх моделей в одному місці: Alembic бачить лише завантажені таблиці
from app.models.attempt import Attempt
from app.models.base import Base
from app.models.card import Card
from app.models.deck import Deck
from app.models.user import User

__all__ = ["Attempt", "Base", "Card", "Deck", "User"]
