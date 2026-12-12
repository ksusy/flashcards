# Звіт до ЛР2. Маршрути, схеми Pydantic і механізм залежностей

- Дисципліна: ОК 24. Технології серверного програмування та API
- Робота: лабораторна робота 2. Маршрути, схеми Pydantic і механізм залежностей
- Предметна область (власна, затверджена в ЛР1): сервіс карток для вивчення — User, Deck, Card, StudyAttempt.
  Головна сутність цієї роботи — колода (Deck), пов'язана — картка (Card).
- Гілка: `lab-02`. Запит на злиття: _створюється після публікації репозиторію на GitHub_.
- Запуск: `uv sync`, потім `uv run uvicorn app.main:app --port 8000` (налаштування беруться з `.env.example`,
  локальний `.env` їх перекриває).

## 1. Структура

```
app/main.py            застосунок, lifespan, middleware X-Process-Time, include_router (жодного @app.get)
app/core/config.py     Settings(BaseSettings): обов'язкове app_name без усталеного значення
app/api/               system.py (/health і вимірювальні маршрути ЛР1), decks.py, cards.py, admin.py, deps.py
app/schemas/           deck.py, card.py
app/services/          deck.py, card.py, errors.py (Conflict)
app/repositories/      memory.py (Store), deck.py, card.py
tests/                 conftest.py, test_decks.py, test_cards.py, test_layers.py, test_system.py
```

Без обов'язкової змінної застосунок падає на старті ([missing_env.txt](evidence/missing_env.txt)):
`ValidationError ... app_name  Field required`.

## 2. Маршрути

Користувач-заглушка: заголовок `X-User-Id` (1 — admin, 2 і 3 — user), справжній токен буде в ЛР5.

- GET `/api/v1/decks` — 200; вхід: query `q`, `limit` 1..100, `offset` 0..10000; вихід `list[DeckPublic]`
- POST `/api/v1/decks` — 201 + `Location`; вхід `DeckCreate`; вихід `DeckPublic`
- GET `/api/v1/decks/{deck_id}` — 200; вихід `DeckPublic`
- PATCH `/api/v1/decks/{deck_id}` — 200; вхід `DeckUpdate`; вихід `DeckPublic`
- DELETE `/api/v1/decks/{deck_id}` — 204, без тіла
- POST `/api/v1/decks/{deck_id}/cards` — 201 + `Location`; вхід `CardCreate`; вихід `CardPublic`
- GET `/api/v1/decks/{deck_id}/cards` — 200; вхід `limit`, `offset`; вихід `list[CardPublic]`
- GET `/api/v1/cards/{card_id}` — 200; вихід `CardPublic`
- DELETE `/api/v1/admin/cards/{card_id}` — 204 (роутер `/admin` під `require_admin`)
- DELETE `/api/v1/admin/decks/{deck_id}` — 204 (той самий роутер; у підписі прав немає)
- GET `/health` — 200, вихід `Health`; плюс вимірювальні `/sync`, `/async`, `/hash`, `/hash-thread` з ЛР1

Відмови: 401 без/з невідомим `X-User-Id`, 403 не-admin у `/admin`, 404 немає об'єкта, 409 дубль назви колоди
в того самого власника або PATCH, що порушує правило `new_per_day <= daily_goal` разом зі збереженим значенням,
422 порушення схеми, 400 порожнє тіло PATCH. Перевірка «одна модель з двох боків»: ні в одному маршруті вхід і вихід
не збігаються ([mechanical_checks.txt](evidence/mechanical_checks.txt), таблиця з `docs/openapi.json`).

## 3. Схеми головної сутності з поясненням меж

```python
from datetime import datetime
from typing import Annotated, Any, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# назва вміщується в один рядок списку колод на телефоні
Title = Annotated[str, Field(min_length=1, max_length=100, examples=["Іспанська A1"])]
# опис — абзац, не стаття
Description = Annotated[str, Field(max_length=500, examples=["Дієслова теперішнього часу"])]
# 0 означало б «не вчити»; понад 500 повторень на день — помилка вводу
DailyGoal = Annotated[int, Field(ge=1, le=500)]
# 0 дозволено: день лише повторень без нових карток
NewPerDay = Annotated[int, Field(ge=0, le=100)]


def squash(value: Any) -> Any:
    # до перевірки меж: "   " стає "", і min_length його відхиляє
    return " ".join(value.split()) if isinstance(value, str) else value


def check_new_within_goal(new_per_day: int | None, daily_goal: int | None) -> None:
    if new_per_day is not None and daily_goal is not None and new_per_day > daily_goal:
        raise ValueError("new_per_day не може перевищувати daily_goal")


class DeckBase(BaseModel):
    title: Title
    description: Description = ""
    daily_goal: DailyGoal = 20
    new_per_day: NewPerDay = 10


class DeckCreate(DeckBase):
    model_config = ConfigDict(extra="forbid")

    _squash_title = field_validator("title", mode="before")(squash)

    @model_validator(mode="after")
    def new_within_goal(self) -> Self:
        check_new_within_goal(self.new_per_day, self.daily_goal)
        return self


class DeckUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    description: Description | None = None
    daily_goal: DailyGoal | None = None
    new_per_day: NewPerDay | None = None

    _squash_title = field_validator("title", mode="before")(squash)

    @field_validator("*")
    @classmethod
    def no_null(cls, value: Any) -> Any:
        # пропущене поле лишається None без валідації; явний null затер би обов'язкове поле
        if value is None:
            raise ValueError("null не дозволено: поле можна лише не надсилати")
        return value

    @model_validator(mode="after")
    def new_within_goal(self) -> Self:
        # лише коли надіслано обидва поля; пару «нове + збережене» перевіряє сервіс
        check_new_within_goal(self.new_per_day, self.daily_goal)
        return self


class DeckPublic(DeckBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    created_at: datetime
```

- `title` 1..100: порожня назва не відрізнить колоду в списку; 100 символів — один рядок у списку на телефоні.
  `field_validator(mode="before")` стискає пробіли до перевірки меж, тому `"   "` стає `""` і відхиляється
  (`min_length` сама по собі пропустила б три пробіли).
- `description` ≤ 500: опис колоди — абзац; довший текст — помилка (вставили матеріал не в те поле).
- `daily_goal` 1..500: 0 означав би «не вчити», понад 500 повторень на день — помилка вводу (зайвий нуль).
- `new_per_day` 0..100: 0 дозволено — день лише повторень; понад 100 нових карток на день не засвоюються.
- `model_validator(mode="after")`: нових карток на день не може бути більше, ніж усього повторень.
  У PATCH, де надіслано лише одне з двох полів, правило перевіряє сервіс разом зі збереженим значенням → 409.
- `extra="forbid"` на вході: `owner_id` у тілі дає 422 (`extra_forbidden`), власника бере залежність.
- `no_null` у `DeckUpdate`: явний `null` дає 422 (знайдено на рев'ю, до виправлення був 500).
- `from_attributes=True` на виході: схема читає об'єкт сховища (у ЛР4 — модель ORM).

Схеми картки ([app/schemas/card.py](../../app/schemas/card.py)): `front` 1..300 (одна сторона картки),
`back` 1..1000 (переклад із прикладом), `str_strip_whitespace=True`, `extra="forbid"`.

## 4. Залежності

```python
import logging
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel

from app.repositories.card import CardRepo
from app.repositories.deck import DeckRepo
from app.repositories.memory import Store
from app.services.card import CardService
from app.services.deck import DeckService

log = logging.getLogger("uvicorn.error")


async def get_store(request: Request) -> Store:
    # сховище живе довше за запит: його створює lifespan
    store: Store = request.app.state.store
    return store


StoreDep = Annotated[Store, Depends(get_store)]


async def get_decks(store: StoreDep) -> AsyncIterator[DeckService]:
    try:
        yield DeckService(DeckRepo(store))
    finally:
        # у ЛР4 тут закриватиметься сесія БД; виконується навіть після винятку в обробнику
        log.debug("deck repo released")


async def get_cards(store: StoreDep) -> AsyncIterator[CardService]:
    try:
        yield CardService(CardRepo(store))
    finally:
        log.debug("card repo released")


async def current_user(
    store: StoreDep, x_user_id: Annotated[int | None, Header()] = None
) -> SimpleNamespace:
    # заглушка до ЛР5: ідентифікатор із заголовка замість токена
    user = store.rows("users").get(x_user_id) if x_user_id else None
    if user is None:
        raise HTTPException(401, "потрібен заголовок X-User-Id відомого користувача")
    return user


CurrentUser = Annotated[SimpleNamespace, Depends(current_user)]


async def require_admin(user: CurrentUser) -> None:
    if user.role != "admin":
        raise HTTPException(403, "потрібна роль admin")


class Pagination(BaseModel):
    limit: int
    offset: int


async def pagination(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    # стеля: глибший зсув без пошуку ніхто не гортає, а для БД (ЛР4) він дорогий
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> Pagination:
    return Pagination(limit=limit, offset=offset)


Decks = Annotated[DeckService, Depends(get_decks)]
Cards = Annotated[CardService, Depends(get_cards)]
Page = Annotated[Pagination, Depends(pagination)]
```

Фрагмент обробника. Без залежностей (варіант для порівняння, у репозиторії такого коду не було):

```python
@router.post("", status_code=201)
async def create_deck(data: DeckCreate, request: Request, response: Response,
                      x_user_id: int | None = Header(None)) -> DeckPublic:
    store = request.app.state.store                           # 1. знайти сховище
    user = store.rows("users").get(x_user_id) if x_user_id else None
    if user is None:                                          # 2. автентифікація
        raise HTTPException(401, "...")
    service = DeckService(DeckRepo(store))                    # 3. зібрати сервіс
    try:
        deck = service.create(user.id, data)                  # 4. бізнес-дія
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc           # 5. переклад помилки
    response.headers["Location"] = f"/api/v1/decks/{deck.id}" # 6. заголовок
    return DeckPublic.model_validate(deck)                    # 7. схема виходу
```

Із залежностями ([app/api/decks.py](../../app/api/decks.py)):

```python
@router.post("", status_code=201)
async def create_deck(
    data: DeckCreate, decks: Decks, user: CurrentUser, response: Response
) -> DeckPublic:
    try:
        deck = decks.create(user.id, data)
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    response.headers["Location"] = f"/api/v1/decks/{deck.id}"
    return DeckPublic.model_validate(deck)
```

Обов'язків обробника було 7, стало 4 (бізнес-дія, переклад помилки, заголовок, схема виходу). Сховище,
користувач і сервіс приходять із залежностей, у тестах сховище підмінюється одним рядком
`app.dependency_overrides[get_store] = lambda: store`.

Порядок виконання і кешування ([order_log.txt](evidence/order_log.txt)): на запит `middleware before →
get_store → current_user → handler → middleware after → cleanup get_decks`. `get_store` друкується один раз,
хоча його просять і `current_user`, і `get_decks`: результат кешується в межах запиту. `lifespan: start` і
`lifespan: stop` — по одному разу на процес.

## 5. Протоколи перевірки

### 5.1 Створення: 201 і Location ([create_201.txt](evidence/create_201.txt))

```
$ curl -i -X POST localhost:8000/api/v1/decks -H "X-User-Id: 2" -H "Content-Type: application/json" -d '{"title":"Іспанська A1","description":"Дієслова","daily_goal":30,"new_per_day":5}'
HTTP/1.1 201 Created
date: Wed, 16 Dec 2026 14:15:42 GMT
server: uvicorn
content-length: 161
content-type: application/json
location: /api/v1/decks/1
x-process-time: 29.8

{
    "title": "Іспанська A1",
    "description": "Дієслова",
    "daily_goal": 30,
    "new_per_day": 5,
    "id": 1,
    "owner_id": 2,
    "created_at": "2026-12-16T14:15:43.857081Z"
}

$ curl -i localhost:8000/api/v1/decks/1 -H "X-User-Id: 2"
HTTP/1.1 200 OK
date: Wed, 16 Dec 2026 14:15:43 GMT
server: uvicorn
content-length: 161
content-type: application/json
x-process-time: 1.6

{
    "title": "Іспанська A1",
    "description": "Дієслова",
    "daily_goal": 30,
    "new_per_day": 5,
    "id": 1,
    "owner_id": 2,
    "created_at": "2026-12-16T14:15:43.857081Z"
}
```

### 5.2 Порушення меж: 422 з повним списком полів ([bounds_422.txt](evidence/bounds_422.txt))

```
$ curl -i -X POST localhost:8000/api/v1/decks -H "X-User-Id: 2" -d '{"title":"   ","daily_goal":0,"new_per_day":101,"owner_id":1}'
HTTP/1.1 422 Unprocessable Content
date: Wed, 16 Dec 2026 14:15:43 GMT
server: uvicorn
content-length: 516
content-type: application/json
x-process-time: 3.3

{
    "detail": [
        {
            "type": "string_too_short",
            "loc": [
                "body",
                "title"
            ],
            "msg": "String should have at least 1 character",
            "input": "",
            "ctx": {
                "min_length": 1
            }
        },
        {
            "type": "greater_than_equal",
            "loc": [
                "body",
                "daily_goal"
            ],
            "msg": "Input should be greater than or equal to 1",
            "input": 0,
            "ctx": {
                "ge": 1
            }
        },
        {
            "type": "less_than_equal",
            "loc": [
                "body",
                "new_per_day"
            ],
            "msg": "Input should be less than or equal to 100",
            "input": 101,
            "ctx": {
                "le": 100
            }
        },
        {
            "type": "extra_forbidden",
            "loc": [
                "body",
                "owner_id"
            ],
            "msg": "Extra inputs are not permitted",
            "input": 1
        }
    ]
}

$ curl -i "localhost:8000/api/v1/decks?limit=0" -H "X-User-Id: 2"
HTTP/1.1 422 Unprocessable Content
date: Wed, 16 Dec 2026 14:15:44 GMT
server: uvicorn
content-length: 144
content-type: application/json
x-process-time: 2.4

{
    "detail": [
        {
            "type": "greater_than_equal",
            "loc": [
                "query",
                "limit"
            ],
            "msg": "Input should be greater than or equal to 1",
            "input": "0",
            "ctx": {
                "ge": 1
            }
        }
    ]
}
```

### 5.3 PATCH одного поля, DELETE, 404, 401 ([patch_delete_401.txt](evidence/patch_delete_401.txt))

PATCH змінив лише `daily_goal` (30 → 50); `title`, `description`, `new_per_day`, `created_at` збереглися.

```
$ curl -i -X PATCH localhost:8000/api/v1/decks/1 -H "X-User-Id: 2" -d '{"daily_goal":50}'
HTTP/1.1 200 OK
date: Wed, 16 Dec 2026 14:15:44 GMT
server: uvicorn
content-length: 161
content-type: application/json
x-process-time: 1.8

{
    "title": "Іспанська A1",
    "description": "Дієслова",
    "daily_goal": 50,
    "new_per_day": 5,
    "id": 1,
    "owner_id": 2,
    "created_at": "2026-12-16T14:15:43.857081Z"
}

$ curl -i -X DELETE localhost:8000/api/v1/decks/1 -H "X-User-Id: 2"
HTTP/1.1 204 No Content
date: Wed, 16 Dec 2026 14:15:44 GMT
server: uvicorn
content-type: application/json
x-process-time: 1.4


$ curl -i localhost:8000/api/v1/decks/1 -H "X-User-Id: 2"
HTTP/1.1 404 Not Found
date: Wed, 16 Dec 2026 14:15:46 GMT
server: uvicorn
content-length: 47
content-type: application/json
x-process-time: 0.9

{
    "detail": "колоду не знайдено"
}

$ curl -i localhost:8000/api/v1/decks   # без X-User-Id
HTTP/1.1 401 Unauthorized
date: Wed, 16 Dec 2026 14:15:46 GMT
server: uvicorn
content-length: 98
content-type: application/json
x-process-time: 1.0

{
    "detail": "потрібен заголовок X-User-Id відомого користувача"
}
```

Захищений роутер `/admin` ([admin_router.txt](evidence/admin_router.txt)): без заголовка 401, user — 403,
admin — 204. Маршрут `DELETE /admin/decks/{deck_id}` не згадує права у своєму підписі, але захищений.

## 6. Тести

```
$ uv run pytest -q
.......................                                                  [100%]
23 passed in 1.24s

$ uv run pytest -q tests/test_layers.py   # коректний код
3 passed in 0.04s

# навмисне порушення: дописано "from fastapi import HTTPException" у app/services/deck.py
$ uv run pytest -q tests/test_layers.py
E       AssertionError: assert ['app\\servic...TTPException'] == []
E         Left contains one more item: 'app\\services\\deck.py: from fastapi import HTTPException'
tests\test_layers.py:25: AssertionError
FAILED tests/test_layers.py::test_layer_imports[app/services] - AssertionErro...
1 failed, 2 passed in 0.28s

# порушення прибрано
3 passed in 0.04s
```

## 7. Висновки

З обробників у схеми перейшли межі полів, нормалізація назви, правило «нових ≤ усього» для створення,
заборона чужих полів (`owner_id`) і явного `null`. У залежності перейшли пошук сховища, визначення користувача
(401), перевірка ролі (403, на рівні роутера) і межі `limit`/`offset`. У сервісі лишились лише правила, яким
потрібне сховище (дубль назви, правило двох полів у PATCH) — вони дають 409, а не 422. Найбільше труднощів дав
PATCH: поле «необов'язкове» в схемі означає «можна не надсилати», а не «можна надіслати null». Без окремого
валідатора явний `null` проходив схему й ламав об'єкт (500); це знайшлося на рев'ю й закрито тестом.
