import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_required_variable_has_no_silent_default(monkeypatch: pytest.MonkeyPatch) -> None:
    # без .env і без змінної середовища сервіс має впасти, а не взяти значення з .env.example
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)
