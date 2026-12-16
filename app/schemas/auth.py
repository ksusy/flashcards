from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr

from app.models import Role
from app.schemas.common import Storable

# пошта без регістру: Ann@x.ua і ann@x.ua — один акаунт
Email = Annotated[
    str,
    Field(
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        examples=["ann@example.com"],
        description="пошта для входу; регістр не важить",
    ),
    AfterValidator(str.lower),
    Storable,
]
# SecretStr не друкує пароль у repr і журналі; 128 — щоб не хешувати мегабайти
Password = Annotated[
    SecretStr, Field(min_length=8, max_length=128, description="пароль, 8–128 символів")
]


class Register(BaseModel):
    # приклад копіюється в curl без правок; tests/test_examples.py тримає його в межах схеми
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"email": "ann@example.com", "password": "correct horse battery"}]
        },
    )

    email: Email
    password: Password


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    role: Role
    created_at: datetime


class TokenPair(BaseModel):
    # імена полів — з RFC 6749, їх чекають стандартні клієнти
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class RefreshIn(BaseModel):
    # приклад копіюється в curl без правок; tests/test_examples.py тримає його в межах схеми
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"refresh_token": "<refresh_token з відповіді POST /api/v1/auth/token>"}]
        },
    )

    refresh_token: str = Field(
        min_length=1, max_length=1000, description="refresh-токен з відповіді POST /auth/token"
    )
