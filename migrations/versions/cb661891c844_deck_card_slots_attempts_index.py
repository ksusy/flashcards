"""deck card slots, attempts index

Revision ID: cb661891c844
Revises: f712be90b1a4
Create Date: 2026-12-16 15:45:20.604191

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "cb661891c844"
down_revision: str | Sequence[str] | None = "f712be90b1a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Лічильник вільних місць у колоді та індекс журналу спроб."""
    # 1. колонка спершу NULL: у таблиці вже є колоди, і правильне значення в кожної своє
    op.add_column("decks", sa.Column("card_slots", sa.Integer(), nullable=True))
    # 2. заповнення чистим SQL, а не моделлю: модель згодом зміниться, міграція — ні
    op.execute(
        "UPDATE decks SET card_slots ="
        " greatest(0, 500 - (SELECT count(*) FROM cards WHERE cards.deck_id = decks.id))"
    )
    # 3. лише тепер NOT NULL; server_default — для нових колод
    op.alter_column("decks", "card_slots", nullable=False, server_default="500")
    # autogenerate не бачить CHECK: додано руками
    op.create_check_constraint("ck_decks_card_slots_nonneg", "decks", "card_slots >= 0")
    op.create_index(
        "ix_attempts_user_answered", "attempts", ["user_id", "answered_at", "id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_attempts_user_answered", table_name="attempts")
    op.drop_constraint("ck_decks_card_slots_nonneg", "decks", type_="check")
    op.drop_column("decks", "card_slots")
