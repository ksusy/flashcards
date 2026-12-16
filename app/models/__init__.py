# імпорт усіх моделей в одному місці: Alembic бачить лише завантажені таблиці
from app.models.attempt import Attempt
from app.models.base import Base
from app.models.card import Card
from app.models.deck import Deck
from app.models.job import Job
from app.models.token import RefreshToken
from app.models.user import Role, User

__all__ = ["Attempt", "Base", "Card", "Deck", "Job", "RefreshToken", "Role", "User"]
