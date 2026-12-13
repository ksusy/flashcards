# Звіт до ЛР5. Автентифікація й авторизація

- Дисципліна: ОК 24. Технології серверного програмування та API
- Робота: лабораторна робота 5. Автентифікація, токени, ролі й перевірка доступу до об'єкта
- Предметна область: сервіс карток для вивчення — User, Deck, Card, StudyAttempt.
- Гілка: `lab-05` (у методичці — `lab-05-auth`; назва за правилом репозиторію). Запит на злиття:
  _створюється після публікації репозиторію на GitHub_.
- Запуск з чистого клону: `uv sync`, `make run`. `make` при першому запуску створює `.env` з випадковим
  `JWT_SECRET` (32 байти, 64 hex-символи); `.env` у `.gitignore`, у `.env.example` лише ім'я змінної.

Ролі предметної області:

| Роль | Що може |
|---|---|
| `user` | власні колоди, картки, спроби: читання й зміна |
| `moderator` (працівник) | читає всі колоди, картки й спроби (модерація вмісту), змінює лише свої |
| `admin` | те саме, що moderator, плюс `/admin`: вилучає будь-яку колоду чи картку |

## 1. Коміти

| Коміт | Що |
|---|---|
| `b65848f` | чекліст, залежності argon2-cffi, pyjwt, python-multipart |
| `db0bec7` | `JWT_SECRET` і параметри Argon2 у Settings, `.env` генерує make, калібрування |
| `06bff33` | модель акаунта й `refresh_tokens`, третя міграція |
| `ee8895b` | Argon2id і JWT, `/auth/register`, `/auth/token`, `/auth/me`, залежність «хто ти» |
| `10ea407` | вимір часу входу **до** хеша-пустушки |
| `37ff0e9` | хеш-пустушка, вимір **після** |
| `315da97` | `/auth/refresh` з одноразовим обміном і скасуванням родини, `/auth/logout` |
| `ebfa438` | ролі, фабрика `require_role`, `/admin` закритий на рівні роутера |
| `51c94d7` | перехресні тести |
| `eaac8ee` | маскування пароля у відповіді 422 |
| `b733fa0` | контракт: рядки `/auth`, правила 401/403/404, звірка з OpenAPI 21/21 |
| `5268ea9` | рев'ю: тест, що реєстрація не приймає `role`, `is_active`, `id` |

## 2. Секрет підпису

`jwt_secret: SecretStr = Field(min_length=32)` у [app/core/config.py](../../app/core/config.py). Значення за
замовчуванням немає, тож застосунок без секрету не стартує. `hide_input_in_errors=True` не дає
закороткому секрету потрапити в текст помилки й журнал. Тести підставляють свій секрет у
[tests/conftest.py](../../tests/conftest.py): ключ, захардкоджений у коді, вони б не пройшли.

```text
$ uv run uvicorn app.main:app   # без .env: JWT_SECRET порожній
pydantic_core._pydantic_core.ValidationError: 1 validation error for Settings
jwt_secret
  Value should have at least 32 items after validation, not 0 [type=too_short]
$ JWT_SECRET=short uv run uvicorn app.main:app
jwt_secret
  Value should have at least 32 items after validation, not 5 [type=too_short]
    For further information visit https://errors.pydantic.dev/2.14/v/too_short
$ make .env
uv run python -c "import secrets; print('JWT_SECRET=' + secrets.token_hex(32))" > .env
$ wc -c .env   # JWT_SECRET= і 64 шістнадцяткові символи
77 .env
$ git check-ignore -v .env
.gitignore:5:.env	.env
$ git status --short .env   # порожньо
```

## 3. Таблиці акаунтів і refresh-токенів

Міграція **`e434bedad223` «accounts and refresh tokens»**
([migrations/versions/e434bedad223_accounts_and_refresh_tokens.py](../../migrations/versions/e434bedad223_accounts_and_refresh_tokens.py)).

**`users`**

| Поле | Тип | Примітка |
|---|---|---|
| `id` | integer PK | |
| `email` | varchar(254), **UNIQUE** `uq_users_email` | зберігається в нижньому регістрі |
| `pw_hash` | varchar(200) NOT NULL | рядок Argon2id: алгоритм, параметри, сіль і хеш разом; колонки `salt` немає |
| `role` | varchar(20), default `'user'`, **CHECK** `ck_users_role` | лише `user`, `moderator`, `admin`; у коді — `StrEnum Role` |
| `is_active` | boolean, default `true` | `false` — вхід і будь-який запит дають 401 одразу |
| `created_at` | timestamptz, default `now()` | |

**`refresh_tokens`**

| Поле | Тип | Примітка |
|---|---|---|
| `id` | integer PK | |
| `token_hash` | varchar(64), **UNIQUE** `uq_refresh_tokens_token_hash` | SHA-256 токена, а не сам токен |
| `family_id` | uuid, **індекс** `ix_refresh_tokens_family_id` | спільний для всіх токенів одного входу |
| `user_id` | integer FK → `users.id` ON DELETE CASCADE | |
| `expires_at` | timestamptz | 30 днів від видачі |
| `used_at` | timestamptz NULL | NULL — ще не обміняний; рядок не видаляється, щоб повтор можна було відрізнити від вигаданого токена |
| `revoked` | boolean, default `false` | скасовується вся родина |
| `created_at` | timestamptz, default `now()` | |

Наскрізні сутності вже мали зовнішні ключі на акаунт з ЛР4: `decks.owner_id` і `attempts.user_id`.

Чернетка autogenerate ([evidence/migration3_draft.py.txt](evidence/migration3_draft.py.txt)) додавала
`pw_hash` одразу `NOT NULL` без значення. На таблиці з трьома користувачами-заглушками з ЛР4 це падає з
`contains null values`. Крім того, autogenerate не бачить CHECK. Правки руками: колонка спершу NULL →
видалення заглушок без пароля (вхід тепер лише за паролем; заглушки повертає `downgrade`) → `NOT NULL` →
`ck_users_role`. Застосування, `downgrade -1` / `upgrade head`, `\d` обох таблиць
([evidence/migration3.txt](evidence/migration3.txt)):

```text
$ uv run alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade cb661891c844 -> e434bedad223, accounts and refresh tokens
$ uv run alembic downgrade -1
INFO  [alembic.runtime.migration] Running downgrade e434bedad223 -> cb661891c844, accounts and refresh tokens
$ uv run alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade cb661891c844 -> e434bedad223, accounts and refresh tokens
$ uv run alembic heads
e434bedad223 (head)
$ docker compose exec db psql -U app -d flashcards -c "\d users"
                                       Table "public.users"
   Column   |           Type           | Collation | Nullable |              Default              
------------+--------------------------+-----------+----------+-----------------------------------
 id         | integer                  |           | not null | nextval('users_id_seq'::regclass)
 email      | character varying(254)   |           | not null | 
 role       | character varying(20)    |           | not null | 'user'::character varying
 created_at | timestamp with time zone |           | not null | now()
 is_active  | boolean                  |           | not null | true
 pw_hash    | character varying(200)   |           | not null | 
Indexes:
    "pk_users" PRIMARY KEY, btree (id)
    "uq_users_email" UNIQUE CONSTRAINT, btree (email)
Check constraints:
    "ck_users_role" CHECK (role::text = ANY (ARRAY['user'::character varying, 'moderator'::character varying, 'admin'::character varying]::text[]))
Referenced by:
    TABLE "attempts" CONSTRAINT "fk_attempts_user_id" FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    TABLE "decks" CONSTRAINT "fk_decks_owner_id" FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
    TABLE "refresh_tokens" CONSTRAINT "fk_refresh_tokens_user_id" FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE

$ docker compose exec db psql -U app -d flashcards -c "\d refresh_tokens"
                                       Table "public.refresh_tokens"
   Column   |           Type           | Collation | Nullable |                  Default                   
------------+--------------------------+-----------+----------+--------------------------------------------
 id         | integer                  |           | not null | nextval('refresh_tokens_id_seq'::regclass)
 token_hash | character varying(64)    |           | not null | 
 family_id  | uuid                     |           | not null | 
 user_id    | integer                  |           | not null | 
 expires_at | timestamp with time zone |           | not null | 
 used_at    | timestamp with time zone |           |          | 
 revoked    | boolean                  |           | not null | false
 created_at | timestamp with time zone |           | not null | now()
Indexes:
    "pk_refresh_tokens" PRIMARY KEY, btree (id)
    "ix_refresh_tokens_family_id" btree (family_id)
    "uq_refresh_tokens_token_hash" UNIQUE CONSTRAINT, btree (token_hash)
Foreign-key constraints:
    "fk_refresh_tokens_user_id" FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE

$ uv run alembic check
No new upgrade operations detected.
```

## 4. Параметри хешування

Argon2id (`argon2-cffi`), **`memory_cost=47104` KiB (46 МіБ), `time_cost=2`, `parallelism=1`**.

Як міряли: [scripts/argon2_calibrate.py](../../scripts/argon2_calibrate.py) для кожного набору параметрів
хешує пароль, потім 15 разів викликає `verify` і бере медіану `time.perf_counter()` (ноутбук Ryzen 7 5825U,
той самий, що в ЛР1):

```text
$ uv run python -m scripts.argon2_calibrate   # медіана 15 перевірок
memory_cost=65536 time_cost=3 parallelism=1: 248.5 ms
memory_cost=65536 time_cost=2 parallelism=1: 174.1 ms
memory_cost=47104 time_cost=2 parallelism=1: 120.3 ms
memory_cost=19456 time_cost=2 parallelism=1: 47.7 ms
```

Вибрано 120.3 мс — середина коридору 50–200 мс. `65536/3` (248.5 мс) виходить за межу: сотня одночасних
входів чекала б у черзі. `19456/2` (47.7 мс) — нижче межі. Перевірка коштує ~0.1 с процесорного часу,
тому `hash_password` і `check_password` викликають Argon2 через `asyncio.to_thread`. Урок ЛР1: синхронна
робота в `async def` зупиняє цикл подій для всіх запитів. Під серією входів сторож циклу подій з ЛР1 не
записав жодного «event loop blocked».

Хеш у базі має вигляд `$argon2id$v=19$m=47104,t=2,p=1$<сіль>$<хеш>`. Тест
`test_same_password_gives_different_hashes` перевіряє префікс `$argon2id$v=19$m=` і що однаковий пароль
дає різні хеші.

## 5. Час відповіді входу до й після хеша-пустушки

[scripts/login_timing.py](../../scripts/login_timing.py): 20 пар запитів `POST /auth/token` з невірним
паролем по черзі для існуючої (`timing@example.com`) і неіснуючої пошти; сервер на :8000 з робочими
параметрами Argon2.

```text
$ uv run python -m scripts.login_timing   # ДО: ранній вихід, коли пошти немає
timing@example.com     медіана  159.0 мс  min  137.6  max  190.3
nobody@example.com     медіана   18.0 мс  min   13.8  max   22.7
різних тіл відповіді: 1  ({"detail":"невірна пошта або пароль"})

$ uv run python -m scripts.login_timing   # ПІСЛЯ: перевірка проти хеша-пустушки
timing@example.com     медіана  151.3 мс  min  136.8  max  160.7
nobody@example.com     медіана  146.7 мс  min  135.7  max  181.5
різних тіл відповіді: 1  ({"detail":"невірна пошта або пароль"})
```

| | Існуюча пошта | Неіснуюча | Різниця |
|---|---|---|---|
| до (ранній вихід, коли пошти немає) | 159.0 мс | 18.0 мс | ×8.8 |
| після (перевірка проти `DUMMY_HASH`) | 151.3 мс | 146.7 мс | 3 % |

Тіло відповіді було однаковим і до виправлення: тест `test_unknown_email_and_wrong_password_look_the_same`
проходив. Пошту видавав лише час. Пустушку рахує той самий `hasher` при старті
([app/core/security.py](../../app/core/security.py)), тож її перевірка коштує стільки ж, скільки справжня.

## 6. Схема токенів

| | access | refresh |
|---|---|---|
| Формат | JWT HS256 | JWT HS256 + рядок у `refresh_tokens` (SHA-256) |
| Строк | **15 хв** (`expires_in: 900`) | **30 днів** |
| Навантаження | `sub`, `exp`, `typ: "access"` — нічого зайвого | `sub`, `exp`, `typ: "refresh"`, `jti` |
| Де перевіряється | локально: підпис і строк, потім акаунт із бази | у базі за SHA-256 |
| Відкликання | неможливе; 15 хв — найгірше вікно | видаленням чинності рядка (`revoked`) |

Декодування: `jwt.decode(..., algorithms=["HS256"], options={"require": ["sub", "exp", "typ"]})`. Білий
список не дає токену обрати алгоритм. `exp` обов'язковий, бо токен без нього був би вічним. Ловиться
`jwt.PyJWTError` — спільний предок помилок бібліотеки, а не `Exception`. Без перевірки `typ == "access"`
refresh, підписаний тим самим ключем, відкривав би API на 30 днів.

```text
$ POST /auth/token  username=petro@example.com  (токени скорочено)
{
    "access_token": "eyJhbGciOiJIUzI1NiIsInR5\u2026",
    "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5\u2026",
    "token_type": "bearer",
    "expires_in": 900
}
$ jwt.decode(access_token, options={'verify_signature': False})
{'sub': '11', 'exp': 1797436096, 'typ': 'access'}
$ GET /api/v1/decks   (без заголовка)
  401  www-authenticate: Bearer  {"detail":"Not authenticated"}
$ GET /api/v1/decks   Authorization: Bearer abc
  401  www-authenticate: Bearer  {"detail":"недійсний або прострочений access-токен"}
$ GET /api/v1/decks   Authorization: Bearer <refresh_token>
  401  www-authenticate: Bearer  {"detail":"недійсний або прострочений access-токен"}
$ GET /api/v1/decks   Authorization: Bearer <access_token>
  200  www-authenticate: None
$ app.openapi()['components']['securitySchemes']   # кнопка Authorize у /docs
{'OAuth2PasswordBearer': {'type': 'oauth2', 'flows': {'password': {'scopes': {}, 'tokenUrl': '/api/v1/auth/token'}}}}
```

**Чому родина скасовується цілком.** Refresh одноразовий: обмін позначає `used_at` і видає нову пару в
тій самій родині. Повтор уже використаного токена означає, що одна й та сама послідовність токенів є у двох
сторін — у власника й у того, хто токен украв або відтворив запит. Сервер не знає, яка зі сторін
легітимна, а скасувавши лише повторений токен, залишив би злодію його нову пару. Тому гасне вся родина
(усі токени цього входу), і власник просто входить знову. Прострочений токен — звичайне завершення, 401
без скасування.

Дві деталі реалізації:

- Обмін — один `UPDATE … WHERE token_hash = … AND used_at IS NULL AND NOT revoked AND expires_at > now()
  RETURNING`. Два паралельні обміни одного токена не отримають дві пари (той самий прийом, що й у гонці ЛР4).
- На повтор маршрут **повертає** `JSONResponse(401)`, а не кидає `HTTPException`. Виняток пройшов би
  через `get_session` і відкотив би транзакцію разом зі скасуванням родини. Тест
  `test_refresh_is_single_use_and_reuse_kills_family` ловить саме це: варіант з `raise` дає 200 на другу
  пару.

Протокол ([evidence/refresh.txt](evidence/refresh.txt)):

```text
$ curl -s -X POST localhost:8000/api/v1/auth/register -H 'Content-Type: application/json' -d '{"email":"petro@example.com","password":"secret-123"}'
{"id":11,"email":"petro@example.com","role":"user","created_at":"2026-12-16T15:09:06.032713Z"}
$ R1=$(curl -s -d 'username=petro@example.com&password=secret-123' localhost:8000/api/v1/auth/token | python -c "import json,sys; print(json.load(sys.stdin)['refresh_token'])")
$ curl -s -w '\n%{http_code}\n' -H 'Content-Type: application/json' -d "{\"refresh_token\":\"$R1\"}" localhost:8000/api/v1/auth/refresh   # перший обмін
200
$ (та сама команда з тим самим $R1)   # повтор
{"detail":"недійсний refresh-токен"}
401
$ (та сама команда з $R2 — refresh_token із відповіді першого обміну)
{"detail":"недійсний refresh-токен"}
401
$ docker compose exec db psql -U app -d flashcards -c "select r.id, r.used_at is not null as used, r.revoked from refresh_tokens r join users u on u.id = r.user_id where u.email = 'petro@example.com' order by r.id"
 id | used | revoked 
----+------+---------
  1 | t    | t
  2 | f    | t
(2 rows)
```

## 7. Ланцюг залежностей і ролі

[app/api/deps.py](../../app/api/deps.py):

1. `bearer = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")` — токен із заголовка й схема безпеки в
   OpenAPI (кнопка Authorize у `/docs`).
2. `current_user` — «хто ти»: `access_user_id(token)`, потім `session.get(User, id)`. Немає акаунта або
   `is_active = false` → 401 з `WWW-Authenticate: Bearer`. Звернення до бази робить блокування миттєвим
   (тест `test_deactivated_account_is_401_at_once`).
3. `require_role(*roles)` — фабрика, що повертає залежність з 403. Роутер `/admin` закритий одним
   `dependencies=[Depends(require_role(Role.admin))]`.

`read_scope(user)` — одна функція, що розширює читання для персоналу: `None` (без умови власника) для
moderator і admin, `user.id` для решти. Записи завжди йдуть з `user.id`.

Тести ролей ([tests/test_roles.py](../../tests/test_roles.py)):

- `DELETE /admin/decks/{id}` — 403 для ann і bob (user) та moderator, 204 для admin.
- Новий «порожній» маршрут у роутері з тими самими залежностями, без жодної власної перевірки, дає 403
  звичайному користувачеві й 200 адміну. Захист працює за замовчуванням.
- У `openapi.json` закриті маршрути мають `security`, `/auth/token` — ні.
- moderator читає чужу колоду (200), але PATCH чужої — 404, а DELETE — 204 без змін.

## 8. Аудит маршрутів

Умова власника — функція `owner_is(column, owner_id)` у
[app/repositories/common.py](../../app/repositories/common.py). Вона додає `column == owner_id` у `WHERE`
того самого запиту, поряд з умовою на id; `None` — без умови (персонал на читанні, admin на `/admin`).

| Маршрут | Хто викликає | Над чиїм об'єктом | Де умова власника |
|---|---|---|---|
| `POST /auth/register` | будь-хто | створює свій акаунт | — (ролі й `is_active` у схемі немає, `extra="forbid"`) |
| `POST /auth/token` | будь-хто | свій акаунт за паролем | — |
| `POST /auth/refresh` | власник refresh | своя родина | `app/repositories/token.py:24-37` (за хешем токена) |
| `POST /auth/logout` | власник refresh | своя родина | `app/repositories/token.py` `get` + `revoke_family` за хешем |
| `GET /auth/me` | user+ | себе | `app/api/deps.py` `current_user` (id з токена) |
| `GET /decks` | user+ | свої; персонал — усі | `app/repositories/deck.py:30` |
| `POST /decks` | user+ | створює свою | `app/api/decks.py:34` (`owner_id` з токена; у схемі немає) |
| `GET /decks/{id}` | user+ | свою; персонал — будь-яку | `app/repositories/deck.py:26` |
| `PATCH /decks/{id}` | user+ | лише свою | `app/repositories/deck.py:26` (з `user.id`, `app/api/decks.py:46`) |
| `DELETE /decks/{id}` | user+ | лише свою | `app/repositories/deck.py:70` |
| `GET /decks/{id}/cards` | user+ | свою; персонал — будь-яку | `app/repositories/deck.py:26` і `app/repositories/card.py:42` |
| `POST /decks/{id}/cards` | user+ | лише свою колоду | `app/repositories/deck.py:26` (з `user.id`, `app/api/cards.py:21`) |
| `GET /cards` | user+ | свої; персонал — усі | `app/repositories/card.py:42` |
| `GET /cards/{id}` | user+ | свою; персонал — будь-яку | `app/repositories/card.py:37` |
| `PATCH /cards/{id}` | user+ | лише свою | `app/repositories/card.py:37` і `deck.py:26` (з `user.id`, `app/api/cards.py:54-55`) |
| `DELETE /cards/{id}` | user+ | лише свою | `app/repositories/card.py:56` |
| `POST /attempts` | user+ | на свою картку | `app/repositories/card.py:37` (з `user.id`, `app/api/attempts.py:37`); автор — з токена |
| `GET /attempts` | user+ | свої; персонал — усі | `app/repositories/attempt.py:35` |
| `GET /attempts/{id}` | user+ | свою; персонал — будь-яку | `app/repositories/attempt.py:31` |
| `DELETE /admin/decks/{id}` | лише admin (роутер) | будь-яку | свідомо без умови (`owner_id=None`) |
| `DELETE /admin/cards/{id}` | лише admin (роутер) | будь-яку | свідомо без умови (`owner_id=None`) |

Відповідь «над конкретним об'єктом» плюс «умови немає» трапляється лише в `/admin`, де це рішення ролі
admin, а не дефект. Ідентифікатора власника немає в жодній вхідній схемі: `DeckCreate`, `CardCreate`,
`AttemptCreate` і `Register` мають `extra="forbid"`. Тести: `test_owner_id_in_body_is_rejected`,
`test_register_rejects_privileged_fields`.

## 9. Тести

```text
$ uv run pytest -q
........................................................................ [ 83%]
..............                                                           [100%]
86 passed in 12.41s

$ uv run pytest -v
tests/test_auth.py::test_register_returns_no_secret PASSED               [  1%]
tests/test_auth.py::test_duplicate_email_any_case_is_409 PASSED          [  2%]
tests/test_auth.py::test_same_password_gives_different_hashes PASSED     [  3%]
tests/test_auth.py::test_login_gives_pair_with_minimal_access_payload PASSED [  4%]
tests/test_auth.py::test_unknown_email_and_wrong_password_look_the_same PASSED [  5%]
tests/test_auth.py::test_bad_access_token_is_401[None] PASSED            [  6%]
tests/test_auth.py::test_bad_access_token_is_401[Bearer abc] PASSED      [  8%]
tests/test_auth.py::test_bad_access_token_is_401[refresh] PASSED         [  9%]
tests/test_auth.py::test_deactivated_account_is_401_at_once PASSED       [ 10%]
tests/test_auth.py::test_refresh_is_single_use_and_reuse_kills_family PASSED [ 11%]
tests/test_auth.py::test_expired_refresh_is_401_without_revoking PASSED  [ 12%]
tests/test_auth.py::test_logout_closes_family PASSED                     [ 13%]
tests/test_auth.py::test_password_is_masked_in_422 PASSED                [ 15%]
tests/test_auth.py::test_register_rejects_privileged_fields[extra0] PASSED [ 16%]
tests/test_auth.py::test_register_rejects_privileged_fields[extra1] PASSED [ 17%]
tests/test_auth.py::test_register_rejects_privileged_fields[extra2] PASSED [ 18%]
tests/test_cards.py::test_card_in_deck_and_canonical_url PASSED          [ 19%]
tests/test_cards.py::test_card_in_unknown_deck_is_404 PASSED             [ 20%]
tests/test_collection.py::test_bad_query_is_422[limit-0] PASSED          [ 22%]
tests/test_collection.py::test_bad_query_is_422[limit-101] PASSED        [ 23%]
tests/test_collection.py::test_bad_query_is_422[limit-ceiling] PASSED    [ 24%]
tests/test_collection.py::test_bad_query_is_422[negative-offset] PASSED  [ 25%]
tests/test_collection.py::test_bad_query_is_422[offset-10001] PASSED     [ 26%]
tests/test_collection.py::test_bad_query_is_422[sort-injection] PASSED   [ 27%]
tests/test_collection.py::test_bad_query_is_422[unknown-param] PASSED    [ 29%]
tests/test_collection.py::test_bad_query_is_422[naive-datetime] PASSED   [ 30%]
tests/test_collection.py::test_edge_query_is_200[params0] PASSED         [ 31%]
tests/test_collection.py::test_edge_query_is_200[params1] PASSED         [ 32%]
tests/test_collection.py::test_envelope_and_empty_result PASSED          [ 33%]
tests/test_collection.py::test_sort_and_stable_pages PASSED              [ 34%]
tests/test_collection.py::test_filters_archived_false_and_created_after PASSED [ 36%]
tests/test_collection.py::test_collection_shows_only_own PASSED          [ 37%]
tests/test_cross.py::test_bob_cannot_read_ann_object[/decks/{deck}] PASSED [ 38%]
tests/test_cross.py::test_bob_cannot_read_ann_object[/decks/{deck}/cards] PASSED [ 39%]
tests/test_cross.py::test_bob_cannot_read_ann_object[/cards/{card}] PASSED [ 40%]
tests/test_cross.py::test_bob_cannot_read_ann_object[/attempts/{attempt}] PASSED [ 41%]
tests/test_cross.py::test_bob_cannot_change_ann_object[PATCH-/decks/{deck}-body0] PASSED [ 43%]
tests/test_cross.py::test_bob_cannot_change_ann_object[PATCH-/cards/{card}-body1] PASSED [ 44%]
tests/test_cross.py::test_bob_cannot_change_ann_object[POST-/decks/{deck}/cards-body2] PASSED [ 45%]
tests/test_cross.py::test_bob_cannot_change_ann_object[POST-/attempts-body3] PASSED [ 46%]
tests/test_cross.py::test_bob_cannot_delete_ann_object[/decks/{deck}] PASSED [ 47%]
tests/test_cross.py::test_bob_cannot_delete_ann_object[/cards/{card}] PASSED [ 48%]
tests/test_cross.py::test_collections_are_disjoint_and_complete[decks] PASSED [ 50%]
tests/test_cross.py::test_collections_are_disjoint_and_complete[cards] PASSED [ 51%]
tests/test_cross.py::test_collections_are_disjoint_and_complete[attempts] PASSED [ 52%]
tests/test_decks.py::test_create_returns_201_location_and_public_fields PASSED [ 53%]
tests/test_decks.py::test_owner_id_in_body_is_rejected PASSED            [ 54%]
tests/test_decks.py::test_bounds_give_422_with_all_fields PASSED         [ 55%]
tests/test_decks.py::test_model_validator_new_not_above_goal PASSED      [ 56%]
tests/test_decks.py::test_title_is_normalized PASSED                     [ 58%]
tests/test_decks.py::test_duplicate_title_is_409 PASSED                  [ 59%]
tests/test_decks.py::test_unknown_id_is_404 PASSED                       [ 60%]
tests/test_decks.py::test_patch_keeps_unsent_fields PASSED               [ 61%]
tests/test_decks.py::test_patch_explicit_null_is_422 PASSED              [ 62%]
tests/test_decks.py::test_patch_checks_rule_against_stored_value PASSED  [ 63%]
tests/test_decks.py::test_delete_is_204_without_body PASSED              [ 65%]
tests/test_decks.py::test_limit_bounds PASSED                            [ 66%]
tests/test_decks.py::test_list_filters_by_q PASSED                       [ 67%]
tests/test_decks.py::test_no_user_header_is_401 PASSED                   [ 68%]
tests/test_decks.py::test_admin_router_is_protected PASSED               [ 69%]
tests/test_idempotency.py::test_delete_is_idempotent PASSED              [ 70%]
tests/test_idempotency.py::test_repeat_post_keeps_one_row PASSED         [ 72%]
tests/test_idempotency.py::test_post_without_key_creates_two PASSED      [ 73%]
tests/test_idempotency.py::test_same_key_other_body_is_409 PASSED        [ 74%]
tests/test_layers.py::test_layer_imports[app/api] PASSED                 [ 75%]
tests/test_layers.py::test_layer_imports[app/services] PASSED            [ 76%]
tests/test_layers.py::test_layer_imports[app/repositories] PASSED        [ 77%]
tests/test_n_plus_one.py::test_deck_list_queries_do_not_grow_with_page PASSED [ 79%]
tests/test_race.py::test_last_slot_goes_to_one_of_two PASSED             [ 80%]
tests/test_race.py::test_parallel_retry_with_same_key_gets_first_attempt PASSED [ 81%]
tests/test_repositories.py::test_deck_page_sees_only_owner_and_sorts PASSED [ 82%]
tests/test_roles.py::test_moderator_reads_any_deck_but_cannot_change_it PASSED [ 83%]
tests/test_roles.py::test_admin_routes_only_for_admin PASSED             [ 84%]
tests/test_roles.py::test_new_admin_route_is_closed_without_own_check PASSED [ 86%]
tests/test_roles.py::test_closed_routes_declare_security_in_openapi PASSED [ 87%]
tests/test_rules.py::test_duplicate_front_in_deck_is_409 PASSED          [ 88%]
tests/test_rules.py::test_archived_deck_rejects_changes_with_409 PASSED  [ 89%]
tests/test_rules.py::test_nested_list_equals_filter PASSED               [ 90%]
tests/test_rules.py::test_conflict_after_insert_rolls_back PASSED        [ 91%]
tests/test_rules.py::test_id_beyond_integer_is_422[path] PASSED          [ 93%]
tests/test_rules.py::test_id_beyond_integer_is_422[query-deck] PASSED    [ 94%]
tests/test_rules.py::test_id_beyond_integer_is_422[query-card] PASSED    [ 95%]
tests/test_rules.py::test_id_beyond_integer_is_422[body] PASSED          [ 96%]
tests/test_system.py::test_health PASSED                                 [ 97%]
tests/test_system.py::test_sync_and_async_wait PASSED                    [ 98%]
tests/test_system.py::test_hash_same_in_thread PASSED                    [100%]
============================= 86 passed in 12.62s =============================
```

Перехресні тести ([tests/test_cross.py](../../tests/test_cross.py)), ann створює, bob просить. Кожен ловить
відсутню умову власника в одному маршруті. Перевірено мутацією: коли `owner_is` повертає порожній список,
падають усі 13.

| Тест | Дефект, який ловить |
|---|---|
| `test_bob_cannot_read_ann_object[/decks/{deck}]` | `GET /decks/{id}` без умови власника → bob читає чужу колоду |
| `…[/decks/{deck}/cards]` | вкладений перелік без перевірки колоди → чужі картки |
| `…[/cards/{card}]` | `GET /cards/{id}` без JOIN на власника колоди |
| `…[/attempts/{attempt}]` | `GET /attempts/{id}` без `user_id` → чужий журнал |
| `test_bob_cannot_change_ann_object[PATCH-/decks]` | зміна чужої колоди |
| `…[PATCH-/cards]` | зміна чужої картки |
| `…[POST-/decks/{deck}/cards]` | додавання картки в чужу колоду (і зайняте чуже місце `card_slots`) |
| `…[POST-/attempts]` | відповідь на чужу картку |
| `test_bob_cannot_delete_ann_object[/decks]` | DELETE без умови власника в самому операторі → колода зникає |
| `…[/cards]` | те саме для картки |
| `test_collections_are_disjoint_and_complete[decks/cards/attempts]` | фільтр власника відсутній або в Python: множини ann і bob перетинаються або сума ≠ `count(*)` |

Інші тести авторизації: `test_bad_access_token_is_401` (без заголовка, `Bearer abc`, refresh замість access),
`test_deactivated_account_is_401_at_once`, `test_register_rejects_privileged_fields`, `test_roles.py`.

## 10. Маскування пароля

Маршрут входу й реєстрації не пише тіло в журнал, пароль — `SecretStr` (не друкується в `repr`). Але
стандартна відповідь 422 FastAPI повертала введене значення в полі `input`: `"input":"short7"`. Так пароль
потрапляв у журнали клієнтів і проксі. Обробник `RequestValidationError` у
[app/main.py](../../app/main.py) замінює `input` на `***` для полів з `password` у `loc`
(тест `test_password_is_masked_in_422`):

```text
$ curl -s -X POST localhost:8000/api/v1/auth/register -H 'Content-Type: application/json' -d '{"email":"x@example.com","password":"short7"}'   # до: "input":"short7"
{"detail":[{"type":"too_short","loc":["body","password"],"msg":"Value should have at least 8 items after validation, not 6","input":"***","ctx":{"field_type":"Value","min_length":8,"actual_length":6}}]}
```

## 11. Висновок

З чотирьох помилок навколо входу (різний текст, різний час, колонка salt, `except Exception` у декодуванні)
у власному коді знайшлася одна — **різний час відповіді**. Перша версія `login` виходила одразу, якщо пошти
немає: `if user is None: return None`. Текст відповіді був однаковий, тест на однакове тіло проходив, і
код виглядав правильно. Вимір показав інше: 18 мс для неіснуючої пошти проти 159 мс для існуючої. Таку
різницю у вісім разів видно навіть через мережу, тож маршрут входу працював як безкоштовна перевірка «чи є
такий акаунт».

Від тестів помилку приховувало те, що тести перевіряють *що* повертає сервер (код, тіло, заголовки), а не
*скільки* він думає. Перевірка відповіді не бачить гілки, яка пропускає дорогу операцію. Ловить її лише
вимір часу. Після хеша-пустушки різниця — 3 % (151.3 проти 146.7 мс).

Ще дві знахідки того самого класу «тихих» помилок: пароль повертався в тілі 422 (поле `input`), і не
було тесту, що реєстрація не приймає `role`. Обидві виправлено, на обидві є тести. Решта трьох помилок
відсутні за конструкцією: колонки `salt` немає (сіль усередині рядка Argon2id), ловиться `jwt.PyJWTError`,
а не `Exception`, тексти відмов однакові.
