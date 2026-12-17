# Звіт до ЛР2. Маршрути, схеми Pydantic і механізм залежностей

- Дисципліна: Технології серверного програмування та API
- Робота: лабораторна робота 2. Маршрути, схеми Pydantic і механізм залежностей
- Варіант: власна предметна область flashcards (з ЛР1), сервіс карток для вивчення: User, Deck, Card, StudyAttempt.
  Головна сутність цієї роботи — колода (Deck), пов'язана — картка (Card).
- Репозиторій: <https://github.com/ksusy/flashcards>
- Гілка: [lab-02](https://github.com/ksusy/flashcards/tree/lab-02).
  Запит на злиття: [#1 lab-02 → main](https://github.com/ksusy/flashcards/pull/1).
- Запуск (дві команди з README): `uv sync`, потім `uv run uvicorn app.main:app --port 8000`.
  Перевірка з чистого клону: [clean_clone.txt](evidence/clean_clone.txt).

Усі протоколи нижче — сирий вивід `curl -i` (тіла JSON без переформатування). Сервер для них запускався
на порту 8001, щоб не заважати іншому процесу на 8000; команди однакові для будь-якого порту. Сценарій, що
знімає всі протоколи одним запуском: [protocols.sh](evidence/protocols.sh).

## 0. Мета, умови й технології

**Мета.** Побудувати каркас сервісу, у якому некоректні дані зупиняються на межі застосунку й не доходять
до бізнес-логіки: окремі схеми входу й виходу, спільні залежності, шари з перевірюваним напрямком імпортів.

**Що було на вході й на виході.** На вході — один файл з кількома обробниками з ЛР1 (`/health`, `/sync`,
`/async`, `/hash`, `/hash-thread`). На виході — багатошаровий застосунок з описаним контрактом. Сховище поки в
пам'яті процесу, за інтерфейсом репозиторію: завдання тижня — межа й форма даних, а не збереження.

**Технології.** Python 3.12, FastAPI (маршрути, залежності, OpenAPI), Pydantic v2 (схеми, межі, валідатори),
pydantic-settings (`BaseSettings`), uvicorn (запуск), uv (залежності), pytest + httpx `AsyncClient` (тести),
ruff і mypy (якість коду), curl і Swagger UI (`/docs`) для перевірки.

**Умови завдання з методички і де вони виконані** (докази — у розділах нижче й у `evidence/`):

| Умова методички | Виконано | Доказ |
|---|---|---|
| Каталоги `core`, `api`, `schemas`, `services`, `repos` (у мене `repositories`), `tests`; у `main.py` немає маршрутів | так | розд. 1 |
| `BaseSettings` з обов'язковим полем: без нього старт падає з назвою змінної | так, з застереженням про `.env.example` | розд. 1, `missing_env.txt` |
| По 3 схеми на головну сутність (Deck), 2 на пов'язану (Card); `extra="forbid"` на вході, `from_attributes` на виході | так | розд. 3 |
| Кожне поле має межу; є `field_validator` і `model_validator(mode="after")`; `examples` ≥ 2 полям | так | розд. 3, скріншот DeckCreate |
| 5 маршрутів головної сутності: список з `limit`/`offset` (обидві межі), читання, POST 201 + `Location`, PATCH з `exclude_unset`, DELETE 204 `-> None` | так | розд. 2, 5 |
| ≥ 7 маршрутів разом, у кожного вихідна схема, без `dict`/`Any` | так: 10 маршрутів `/api/v1` | розд. 2, `mechanical_checks.txt` |
| Залежності: джерело даних з `yield`/`finally`, поточний користувач (401), пагінація; синоніми `Annotated` | так | розд. 4 |
| Один проміжний обробник і один `lifespan` | так: `X-Process-Time`, сховище в lifespan | розд. 4, `order_log.txt` |
| Захищений маршрутизатор `APIRouter(dependencies=[...])` | так: `/admin`, 401 / 403 / 204 | розд. 5.4, `admin_router.txt` |
| Тести ≥ 12 з `dependency_overrides` і тест заборонених імпортів | так: 25 тестів, тест шарів | розд. 6 |
| `docs/openapi.json` з `minimum`/`maximum`/`maxLength` | так: 10 / 10 / 9 входжень | `docs/openapi.json` |
| Гілка `lab-02` і запит на злиття | так | шапка |

**Питання вхідного контролю** (короткі відповіді; повніше — у `reports/lab02-explain.md`):

1. `limit: int = 20` без згадки в шляху — це параметр рядка запиту; `?limit=abc` дає 422.
2. П'ять джерел: шлях, рядок запиту, тіло, заголовок, залежність. Клієнт не контролює залежність.
3. `min_length=1` пропускає `"   "` (довжина 3). Виправлення: `field_validator(mode="before")`, що стискає пробіли
   (у мене `squash`), або `str_strip_whitespace=True`.
4. `field_validator` — одне поле, `model_validator(mode="after")` — узгодженість кількох. Для «дата повернення пізніше
   за дату видачі» потрібен `model_validator`.
5. PATCH без `exclude_unset=True`: непередані поля стають `None` і затирають дані.
6. У схемі створення небезпечні `id` і власник: `id` призначає сховище, власника дає залежність поточного користувача.
7. 204 не має тіла, а функція повертає словник. Виправлення: `-> None` без `return`, або код 200 і вихідна схема.

## 1. Структура

```text
app/main.py            застосунок, lifespan, проміжний обробник X-Process-Time, include_router (жодного @app.get)
app/core/config.py     Settings(BaseSettings): обов'язкове app_name без усталеного значення в коді
app/api/               system.py (/health і вимірювальні маршрути ЛР1), decks.py, cards.py, admin.py, deps.py
app/schemas/           deck.py, card.py
app/services/          deck.py, card.py, errors.py (Conflict)
app/repositories/      memory.py (Store), deck.py, card.py
tests/                 conftest.py, test_decks.py, test_cards.py, test_layers.py, test_system.py
```

Каталог названо `repositories`, а не `repos`, як у методичці: так він називається і в наступних роботах.

Налаштування ([missing_env.txt](evidence/missing_env.txt)). У полі `app_name` немає усталеного значення,
але `Settings` читає його з оточення, з `.env` і з `.env.example`, який лежить у репозиторії. Тому з чистого клону
сервіс стартує без жодної змінної: значення приходить із `.env.example`. Падає на старті
(`ValidationError ... app_name Field required`) лише тоді, коли значення немає ніде. Це свідомий компроміс
заради правила «README — рівно дві команди»: без `.env.example` як джерела довелося б третьою командою
створювати `.env`. Ціна: обов'язкове поле фактично отримує значення з репозиторію. У ЛР10 це виправлено:
`Settings` читає лише `.env`, а `.env.example` став тільки зразком.

## 2. Маршрути

Користувач-заглушка: заголовок `X-User-Id` (1 — admin, 2 і 3 — user), справжній токен з'явиться в ЛР5.
Усі маршрути `/api/v1` вимагають цей заголовок (залежність на рівні маршрутизатора), тому в переліку
він окремо не повторюється. Перелік звірено з `docs/openapi.json`
([mechanical_checks.txt](evidence/mechanical_checks.txt), таблиця в кінці).

- GET `/api/v1/decks` — 200; вхід: query `q` (≤ 100 символів), `limit` 1..100, `offset` 0..10000; вихід `list[DeckPublic]`
- POST `/api/v1/decks` — 201 + `Location`; вхід: тіло `DeckCreate`; вихід `DeckPublic`
- GET `/api/v1/decks/{deck_id}` — 200; вхід: шлях `deck_id: int`; вихід `DeckPublic`
- PATCH `/api/v1/decks/{deck_id}` — 200; вхід: шлях `deck_id: int`, тіло `DeckUpdate`; вихід `DeckPublic`
- DELETE `/api/v1/decks/{deck_id}` — 204; вхід: шлях `deck_id: int`; вихід: порожнє тіло
- POST `/api/v1/decks/{deck_id}/cards` — 201 + `Location`; вхід: шлях `deck_id: int`, тіло `CardCreate`; вихід `CardPublic`
- GET `/api/v1/decks/{deck_id}/cards` — 200; вхід: шлях `deck_id: int`, query `limit` 1..100, `offset` 0..10000; вихід `list[CardPublic]`
- GET `/api/v1/cards/{card_id}` — 200; вхід: шлях `card_id: int`; вихід `CardPublic`
- DELETE `/api/v1/admin/cards/{card_id}` — 204; вхід: шлях `card_id: int`; вихід: порожнє тіло; маршрутизатор `/admin` під `require_admin`
- DELETE `/api/v1/admin/decks/{deck_id}` — 204; вхід: шлях `deck_id: int`; вихід: порожнє тіло; той самий маршрутизатор, у підписі прав немає
- GET `/health` — 200; вхід: немає; вихід `Health`. Плюс вимірювальні маршрути ЛР1 `/sync`, `/async` (вихід `Waited`),
  `/hash`, `/hash-thread` (вхід: query `text`; вихід `Digest`)

Коди відмов ([error_codes.txt](evidence/error_codes.txt)):

- 401 — немає `X-User-Id` або користувача з таким номером немає;
- 403 — користувач без ролі admin у маршрутизаторі `/admin`;
- 404 — немає колоди чи картки;
- 409 — дублікат назви колоди в того самого власника (без урахування регістру) або PATCH, після якого
  `new_per_day` перевищив би збережене `daily_goal`;
- 422 — порушення схеми: межі, зайве поле, явний `null` у PATCH, нечисловий `X-User-Id`;
- 400 — PATCH з порожнім об'єктом `{}` (зовсім порожнє тіло — це 422 «Field required»).

Перевірка «одна модель з двох боків»: у жодному маршруті вхідна схема не збігається з вихідною (таблиця
в [mechanical_checks.txt](evidence/mechanical_checks.txt)).

## 3. Схеми головної сутності з поясненням меж

Текст [app/schemas/deck.py](../../app/schemas/deck.py):

```python
from datetime import datetime
from typing import Annotated, Any, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# назва — коротка мітка колоди; понад 100 символів означає, що в назву вставили опис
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

Звідки межі і яку помилку вони відхиляють:

- `title` 1..100. Порожня назва не дає відрізнити колоду в списку. Назва — коротка мітка колоди
  (на кшталт «Іспанська A1»); рядок понад 100 символів означає, що в назву вставили опис.
  `field_validator(mode="before")` стискає пробіли до перевірки меж, тому `"   "` стає `""` і відхиляється
  (`min_length` сама по собі пропустила б три пробіли).
- `description` ≤ 500. Опис колоди — кілька речень; довший текст — це навчальний матеріал, вставлений не в те поле.
- `daily_goal` 1..500. 0 означав би «не вчити», і колода тоді не потрібна. Верхня межа — помилка вводу
  із зайвим нулем: 5000 повторень на день не робить ніхто.
- `new_per_day` 0..100. 0 дозволено: день лише повторень без нових карток. Понад 100 нових карток на день —
  помилка вводу: кожна нова картка потім повертається на повторення, і такий темп швидко впирається в `daily_goal`.
- Усталені 20 і 10 — помірний старт, для якого правило «нових ≤ усього» виконується без втручання користувача.
- `model_validator(mode="after")`: нових карток на день не може бути більше, ніж усього повторень.
  У PATCH, де надіслано лише одне з двох полів, правило перевіряє сервіс разом зі збереженим значенням → 409.
- `extra="forbid"` на вході: `owner_id` у тілі дає 422 (`extra_forbidden`), власника бере залежність.
- `no_null` у `DeckUpdate`: явний `null` дає 422. Його додано після перегляду коду (коміт 607f55d): до того
  `{"title": null}` проходив схему, записував `None` в обов'язкове поле сховища, і вже відповідь PATCH
  падала з 500, бо `DeckPublic` не приймає `None`.
  Тест: `test_patch_explicit_null_is_422`.
- `from_attributes=True` на виході: схема читає об'єкт сховища (у ЛР4 — модель ORM).

Схеми картки ([app/schemas/card.py](../../app/schemas/card.py)): `front` 1..300 (одна сторона картки),
`back` 1..1000 (переклад із прикладом), `str_strip_whitespace=True`, `extra="forbid"`.

Перевірка схеми без сервера ([schema_errors.txt](evidence/schema_errors.txt)): `ValidationError` називає всі три
порушення одразу (порожня назва, `daily_goal=0`, зайвий `owner_id`), а не лише перше.

## 4. Залежності

Текст [app/api/deps.py](../../app/api/deps.py):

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

Фрагмент обробника. Варіанта без залежностей у репозиторії не було: маршрути колод з'явилися одразу
з ними (коміт a79e4c2). Тому «до» — це гіпотетичний обробник із тими самими обов'язками, написаний
для порівняння:

```python
@router.post("", status_code=201)
async def create_deck(
    data: DeckCreate, request: Request, response: Response, x_user_id: int | None = Header(None)
) -> DeckPublic:
    store = request.app.state.store  # 1. знайти сховище
    user = store.rows("users").get(x_user_id) if x_user_id else None
    if user is None:  # 2. автентифікація
        raise HTTPException(401, "...")
    service = DeckService(DeckRepo(store))  # 3. зібрати сервіс
    try:
        deck = service.create(user.id, data)  # 4. бізнес-дія
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc  # 5. переклад помилки
    response.headers["Location"] = f"/api/v1/decks/{deck.id}"  # 6. заголовок
    return DeckPublic.model_validate(deck)  # 7. схема виходу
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
`app.dependency_overrides[get_store] = lambda: store` ([tests/conftest.py](../../tests/conftest.py)).

Порядок виконання і кешування ([order_log.txt](evidence/order_log.txt), тимчасові рядки журналу `ORDER`
у код не комітились): на запит `middleware before → get_store → current_user → handler → middleware after →
cleanup get_decks`. `get_store` друкується один раз, хоча його просять і `current_user`, і `get_decks`:
результат кешується в межах запиту. `lifespan: start` і `lifespan: stop` — по одному разу на процес.

## 5. Протоколи перевірки

### 5.1 Створення: 201 і Location ([create_201.txt](evidence/create_201.txt))

```text
$ curl -s -i -X POST localhost:8001/api/v1/decks -H "X-User-Id: 2" -H "Content-Type: application/json" -d '{"title":"Іспанська A1","description":"Дієслова","daily_goal":30,"new_per_day":5}'
HTTP/1.1 201 Created
date: Thu, 17 Dec 2026 00:49:11 GMT
server: uvicorn
content-length: 161
content-type: application/json
location: /api/v1/decks/1
x-process-time: 18.0

{"title":"Іспанська A1","description":"Дієслова","daily_goal":30,"new_per_day":5,"id":1,"owner_id":2,"created_at":"2026-12-17T00:49:12.462030Z"}

$ curl -s -i localhost:8001/api/v1/decks/1 -H "X-User-Id: 2"
HTTP/1.1 200 OK
date: Thu, 17 Dec 2026 00:49:11 GMT
server: uvicorn
content-length: 161
content-type: application/json
x-process-time: 1.5

{"title":"Іспанська A1","description":"Дієслова","daily_goal":30,"new_per_day":5,"id":1,"owner_id":2,"created_at":"2026-12-17T00:49:12.462030Z"}
```

Заголовок `date` на секунду раніший за `created_at`: uvicorn оновлює кешований `date` раз на секунду,
а `created_at` ставить сховище в момент запису.

### 5.2 Порушення меж: 422 з повним списком полів ([bounds_422.txt](evidence/bounds_422.txt))

```text
$ curl -s -i -X POST localhost:8001/api/v1/decks -H "X-User-Id: 2" -H "Content-Type: application/json" -d '{"title":"   ","daily_goal":0,"new_per_day":101,"owner_id":1}'
HTTP/1.1 422 Unprocessable Content
date: Thu, 17 Dec 2026 00:49:12 GMT
server: uvicorn
content-length: 516
content-type: application/json
x-process-time: 1.7

{"detail":[{"type":"string_too_short","loc":["body","title"],"msg":"String should have at least 1 character","input":"","ctx":{"min_length":1}},{"type":"greater_than_equal","loc":["body","daily_goal"],"msg":"Input should be greater than or equal to 1","input":0,"ctx":{"ge":1}},{"type":"less_than_equal","loc":["body","new_per_day"],"msg":"Input should be less than or equal to 100","input":101,"ctx":{"le":100}},{"type":"extra_forbidden","loc":["body","owner_id"],"msg":"Extra inputs are not permitted","input":1}]}

$ curl -s -i "localhost:8001/api/v1/decks?limit=0" -H "X-User-Id: 2"
HTTP/1.1 422 Unprocessable Content
date: Thu, 17 Dec 2026 00:49:12 GMT
server: uvicorn
content-length: 144
content-type: application/json
x-process-time: 1.6

{"detail":[{"type":"greater_than_equal","loc":["query","limit"],"msg":"Input should be greater than or equal to 1","input":"0","ctx":{"ge":1}}]}
```

### 5.3 PATCH одного поля: решта збереглася ([patch_200.txt](evidence/patch_200.txt))

PATCH змінив лише `daily_goal` (30 → 50); `title`, `description`, `new_per_day`, `created_at` ті самі,
що в 5.1, і повторне читання це підтверджує.

```text
$ curl -s -i -X PATCH localhost:8001/api/v1/decks/1 -H "X-User-Id: 2" -H "Content-Type: application/json" -d '{"daily_goal":50}'
HTTP/1.1 200 OK
date: Thu, 17 Dec 2026 00:49:12 GMT
server: uvicorn
content-length: 161
content-type: application/json
x-process-time: 2.0

{"title":"Іспанська A1","description":"Дієслова","daily_goal":50,"new_per_day":5,"id":1,"owner_id":2,"created_at":"2026-12-17T00:49:12.462030Z"}

$ curl -s -i localhost:8001/api/v1/decks/1 -H "X-User-Id: 2"
HTTP/1.1 200 OK
date: Thu, 17 Dec 2026 00:49:12 GMT
server: uvicorn
content-length: 161
content-type: application/json
x-process-time: 1.2

{"title":"Іспанська A1","description":"Дієслова","daily_goal":50,"new_per_day":5,"id":1,"owner_id":2,"created_at":"2026-12-17T00:49:12.462030Z"}
```

### 5.4 Інші протоколи

- Видалення: 204 з порожнім тілом, потім 404; картки видаленої колоди зникають разом із нею
  ([delete_204_404.txt](evidence/delete_204_404.txt)).
- Картки: 201 + `Location`, пробіли по краях `front` обрізано, вкладений перелік
  ([cards.txt](evidence/cards.txt)).
- Захищений маршрутизатор `/admin`: без заголовка 401, user — 403, admin — 204
  ([admin_router.txt](evidence/admin_router.txt)). `DELETE /admin/decks/{deck_id}` не згадує права у своєму
  підписі, але захищений (тест `test_admin_router_is_protected`).
- Коди відмов 400, 401, 409, 422 ([error_codes.txt](evidence/error_codes.txt)).

## 6. Тести ([pytest.txt](evidence/pytest.txt))

```text
$ uv run pytest -q -p no:warnings
.........................                                                [100%]
25 passed in 1.26s

$ uv run pytest -q -p no:warnings tests/test_layers.py   # коректний код
...                                                                      [100%]
3 passed in 0.04s

# навмисне порушення: у кінець app/services/deck.py дописано "from fastapi import HTTPException"
$ uv run pytest -q -p no:warnings tests/test_layers.py
.F.                                                                      [100%]
================================== FAILURES ===================================
______________________ test_layer_imports[app/services] _______________________

layer = 'app/services'

    @pytest.mark.parametrize("layer", FORBIDDEN)
    def test_layer_imports(layer: str) -> None:
>       assert violations(layer, FORBIDDEN[layer]) == []
E       AssertionError: assert ['app\\servic...TTPException'] == []
E         
E         Left contains one more item: 'app\\services\\deck.py: from fastapi import HTTPException'
E         Use -v to get more diff

tests\test_layers.py:25: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_layers.py::test_layer_imports[app/services] - AssertionErro...
1 failed, 2 passed in 0.29s

# порушення прибрано: git checkout app/services/deck.py
$ uv run pytest -q -p no:warnings tests/test_layers.py
...                                                                      [100%]
3 passed in 0.04s
```

ruff і mypy: [checks.txt](evidence/checks.txt).

## 7. Відомі обмеження ЛР2

Ці відмінності я бачу й лишаю свідомо: їх закривають наступні роботи, де з'являється відповідна тема.

- Власника колоди ніхто не перевіряє: будь-який відомий користувач читає, змінює й видаляє чужу колоду,
  а перелік показує колоди всіх ([known_limits.txt](evidence/known_limits.txt)). У ЛР3 чужий об'єкт дає 404.
- `docs/openapi.json` описує лише 2xx і 422; коди 400, 401, 403, 404, 409 перелічено тут, але не в документі.
  У ЛР3 їх додано в `responses`.
- У `DeckUpdate` документ дозволяє `null` для кожного поля (`anyOf [..., null]`), а сервер відповідає 422.
  Схему виправлено в ЛР7.
- Відповідь 204 має заголовок `content-type: application/json` без тіла (так робить FastAPI за замовчуванням).
  Прибрано в ЛР3.
- Маршрут `DELETE /api/v1/admin/decks/{deck_id}` повторює `DELETE /api/v1/decks/{deck_id}`. Задум різний:
  звичайний маршрут — власник видаляє свою колоду, адмінський — модератор видаляє будь-яку. Поки перевірки
  власника немає, різниця лише в ролі; адмінський маршрут потрібен, щоб показати захист на рівні маршрутизатора.
- PATCH `{}` на неіснуючу колоду дає 400, а не 404: спершу перевіряється тіло.

## 8. Висновки

З обробників у схеми перейшли межі полів, нормалізація назви, правило «нових ≤ усього» для створення,
заборона чужих полів (`owner_id`) і явного `null`. У залежності перейшли пошук сховища, визначення користувача
(401), перевірка ролі (403, на рівні маршрутизатора) і межі `limit`/`offset`. У сервісі лишились лише правила, яким
потрібне сховище (дублікат назви, правило двох полів у PATCH): вони дають 409, а не 422. Найбільше труднощів дав
PATCH: поле «необов'язкове» в схемі означає «можна не надсилати», а не «можна надіслати null». Без окремого
валідатора явний `null` проходив схему й ламав об'єкт (500); це знайшлося під час перегляду коду й закрито тестом.

## 9. Скріншоти

Усі знімки зроблено з реального запуску сервісу (Swagger UI в Edge, сервер на порту 8002) або це виводи
команд з `evidence/`, відтворені як знімок терміналу (текст той самий, що у відповідних `.txt`).
Каталог: [screenshots/](screenshots/).

**Swagger UI `/docs`: усі маршрути, згруповані тегами system / decks / cards / admin**

![docs](screenshots/docs_swagger.png)

**Схема `DeckCreate`: межі `[1, 100]`, `≤ 500`, `[1, 500]`, `[0, 100]`, приклади, `Additional properties: forbidden`**

![DeckCreate](screenshots/swagger_schema_DeckCreate.png)

**Схема `DeckUpdate`** (усі поля необов'язкові) і **`DeckPublic`** (з `id`, `owner_id`, `created_at`):

![DeckUpdate](screenshots/swagger_schema_DeckUpdate.png)
![DeckPublic](screenshots/swagger_schema_DeckPublic.png)

**Протокол 1. POST → 201 і заголовок `location: /api/v1/decks/1`**

![201](screenshots/swagger_post_201.png)

**Протокол 2. Порушення меж → 422 з усіма полями**

![422](screenshots/swagger_post_422.png)

**Протокол 3. PATCH одного поля → 200, решта полів збережена**

![PATCH](screenshots/swagger_patch_200.png)

**Захищений маршрутизатор: звичайний користувач на `/admin` → 403**

![403](screenshots/swagger_admin_403.png)

**Той самий 422 через curl (`limit=0`, нижня межа; Swagger не відправляє такий запит, бо перевіряє межу сам)**

![curl bounds](screenshots/bounds_422.png)

**Налаштування без обов'язкової змінної: падіння на старті з назвою поля**

![missing env](screenshots/missing_env.png)

**`ValidationError` показує всі три порушення одразу**

![schema errors](screenshots/schema_errors.png)

**Порядок: middleware → get_store (один раз) → current_user → handler → middleware → cleanup; lifespan по разу**

![order](screenshots/order_log.png)

**Механічні перевірки (одна модель з двох боків, `dict`/`Any`, доступ до сховища поза repos, minimum/maximum)**

![mechanical](screenshots/mechanical_checks.png)

**pytest: 25 passed; тест шарів зелений і червоний після навмисного `from fastapi import HTTPException`**

![pytest](screenshots/pytest.png)

**ruff і mypy**

![checks](screenshots/checks.png)

**Чистий клон з GitHub: `uv sync` і запуск**

![clean clone](screenshots/clean_clone.png)
