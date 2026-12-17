# Звіт до ЛР5. Реєстрація, вхід, токени доступу та перевірка прав

- Дисципліна: Технології серверного програмування та API
- Робота: лабораторна робота 5. Реєстрація, вхід, токени доступу та перевірка прав
- Предметна область: сервіс карток для вивчення — User, Deck, Card, StudyAttempt.
- Репозиторій: https://github.com/ksusy/flashcards, гілка
  [`lab-05`](https://github.com/ksusy/flashcards/tree/lab-05) (у методичці — `lab-05-auth`; назва за правилом
  репозиторію). Зміни цієї роботи: https://github.com/ksusy/flashcards/compare/lab-04...lab-05.
- Запуск з чистого клону: `uv sync`, `make run`. Ціль `.env` у Makefile при першому запуску створює `.env` з
  випадковим `JWT_SECRET` (32 байти, 64 hex-символи); `.env` у `.gitignore`, у `.env.example` лише ім'я змінної.

Ролі предметної області:

| Роль | Що може |
|---|---|
| `user` | власні колоди, картки, спроби: читання й зміна |
| `moderator` (працівник) | читає всі колоди, картки й спроби (модерація вмісту), змінює лише свої |
| `admin` | те саме, що moderator, плюс `/admin`: вилучає будь-яку колоду чи картку |

Умови вимірювань. Робоча база `flashcards` уже має схему ЛР10, тому всі протоколи цього звіту знято на
тимчасовій базі `flashcards_l5` у тому самому контейнері PostgreSQL (`DATABASE_URL=…/flashcards_l5`, міграції
гілки `lab-05`). Сервер: `uv run uvicorn app.main:app --port 8000 > srv8000.log 2>&1` — `srv8000.log` у
протоколах означає саме цей журнал. Команди `psql` ідуть через `docker exec flashcards-db-1`, бо `docker compose`
з робочої копії в іншому каталозі шукав би інший проєкт. Ноутбук той самий, що в ЛР1
([measurements/env.txt](../../measurements/env.txt): AMD Ryzen 7 5825U).

## 0. Мета, умови й технології

**Мета роботи** — закрити API так, щоб користувач бачив і змінював лише те, що йому належить: реєстрація з
хешуванням пароля, видача й оновлення токена, три ролі, перевірка права на конкретний об'єкт у кожному маршруті.

**Вхід.** Сервіс з ЛР1–ЛР4: моделі, міграції Alembic, шар доступу до даних, але без автентифікації (користувач
визначався заголовком `X-User-Id`, три заглушки в таблиці `users`). **Вихід.** Таблиці `users` (з `pw_hash`, роллю)
і `refresh_tokens` (родини), маршрути `/auth/register`, `/auth/token`, `/auth/refresh`, `/auth/logout`, `/auth/me`,
ланцюг залежностей «токен → хто ти → роль», умова власника в запитах до бази, `/admin` на рівні роутера,
87 тестів (13 перехресних).

**Технології.** Python 3.12+, uv, FastAPI (`OAuth2PasswordBearer`, залежності), Pydantic v2 і pydantic-settings,
SQLAlchemy 2.x (async) + Alembic, PostgreSQL 17 у docker, argon2-cffi (Argon2id), PyJWT (HS256), python-multipart,
pytest, ruff, mypy.

**Умова методички, виконання й доказ**

| Умова методички | Виконано | Доказ |
|---|---|---|
| Крок 1: залежності через `uv add`, `JWT_SECRET` у `.env`, `.env` у `.gitignore`, `git check-ignore -v .env` | так | розділ 2, [secret.txt](evidence/secret.txt); скріншот `secret.png` |
| Крок 1: `uvicorn` без `JWT_SECRET` падає на старті з помилкою валідації, а не віддає 401 пізніше | так | розділ 2, `secret.txt` (`too_short`) |
| Крок 1: налаштування класом `BaseSettings`, читаються один раз | так | розділ 2, `app/core/config.py` |
| Крок 2: модель акаунта (унікальна пошта, `pw_hash`, роль, активність, час) і `refresh_tokens` (хеш, родина, user, `expires_at`, `used_at`, `revoked`), унікальний індекс на хеш, звичайний на родину | так | розділ 3, [migration3.txt](evidence/migration3.txt) |
| Крок 2: міграція згенерована й прочитана до накату (autogenerate пропускає `server_default`/CHECK) | так | розділ 3, [migration3_draft.py.txt](evidence/migration3_draft.py.txt) і правки |
| Крок 2: `upgrade head` на чистій базі; `\d users` має `pw_hash` і не має `salt`; `downgrade -1` та `upgrade head` без помилок | так | розділ 3, `migration3.txt` |
| Крок 2: зовнішній ключ на акаунт у сутності користувача | так | `decks.owner_id`, `attempts.user_id` (з ЛР4), розділ 3 |
| Крок 3: `POST /auth/register` 201 з `Location`, у тілі немає hash/password | так | розділ 4, [register.txt](evidence/register.txt); скріншот `register.png` |
| Крок 3: `pw_hash` починається з `$argon2id$v=19$m=`; два акаунти з однаковим паролем мають різні хеші | так | розділ 4, `register.txt` |
| Крок 3: повторна пошта дає 409 через помилку унікальності, а не попередній SELECT | так | розділ 4 (`uq_users_email`, `test_duplicate_email_any_case_is_409`) |
| Крок 3: виміряно час перевірки пароля, у коридорі 50–200 мс | так | розділ 4, [argon2_calibrate.txt](evidence/argon2_calibrate.txt): 120,3 мс |
| Крок 4: `POST /auth/token` на формі OAuth2, поле `username`; 200 з `access_token`, `refresh_token`, `token_type=bearer`, `expires_in=900` | так | розділ 6, [token.txt](evidence/token.txt) |
| Крок 4: payload access — `sub`, `exp`, `typ` і нічого зайвого | так | розділ 6, `token.txt` |
| Крок 4: однакові тіла 401 для «немає пошти» і «пароль не той»; час відрізняється ≤10 % (хеш-пустушка) | так | розділ 5, [login_timing.txt](evidence/login_timing.txt): 3,1 % |
| Крок 4 (і вимога звіту): маскування пароля в журналах | так | розділ 10, [mask.txt](evidence/mask.txt) |
| Крок 5: без заголовка, `Bearer abc`, refresh замість access — 401 із `WWW-Authenticate: Bearer`; чинний access — 200 | так | розділ 6, `token.txt` |
| Крок 5: явний список алгоритмів, вимога `exp`, перевірка `typ`, ловиться `jwt.PyJWTError`, а не `Exception` | так | розділ 6 |
| Крок 5: залежність у всіх маршрутах з даними; у `/docs` є кнопка Authorize | так | розділи 6–8; скріншоти `swagger_docs_authorize.png`, `swagger_authorize_ann.png` |
| Крок 6: `POST /auth/refresh`: пошук за SHA-256; перший обмін 200; повтор 401 і скасування всієї родини | так | розділ 6, [refresh.txt](evidence/refresh.txt) (`revoked = t` у всіх рядках родини) |
| Крок 6: прострочений refresh — 401 без скасування родини | частково | лише тест `test_expired_refresh_is_401_without_revoking` (розділ 6, `pytest.txt`); окремого curl-протоколу немає |
| Крок 6: `POST /auth/logout` скасовує родину | так | [demo_live.txt](evidence/demo_live.txt), `test_logout_closes_family` |
| Крок 7: ролі переліком (`StrEnum` + CHECK), фабрика `require_role` з 403 | так | розділи 3, 7 |
| Крок 7: адмін-роутер закритий на рівні роутера; user — 403, admin — 204; «порожній» маршрут у закритому роутері дає 403; `security` в `openapi.json` | так | розділ 7, `demo_live.txt`, `test_roles.py` |
| Крок 8: умова власника в `WHERE` разом з id; зі схем вхідних даних прибрано поля власника; колекції з тією ж умовою й пагінацією | так | розділ 8, `demo_live.txt` (`owner_id` у тілі — 422) |
| Крок 8: перехресні тести на кожен маршрут з id; чужий об'єкт — 404, не 403 і не 200 | так | розділи 8–9: читання, зміна й DELETE чужого — 404; повтор власного DELETE — 204 (ЛР3), див. розділ 8, `delete_foreign.txt` |
| Крок 8: колекції під двома користувачами — різні набори, сума довжин = `count(*)` | так | `test_collections_are_disjoint_and_complete` (розділ 9) |
| Крок 8: аудит усіх маршрутів за трьома питаннями | так | розділ 8 |
| Крок 8: `pytest -q`, не менше чотирьох перехресних (у методичці «14 passed») | так | розділ 9: 87 passed, 13 перехресних; число 14 у методичці — приклад, набір більший |
| Індивідуальне завдання: акаунти з паролем і роллю; register/token/refresh/logout/me; три ролі (user, moderator, admin) | так | розділи 3, 6, 7 |
| Індивідуальне завдання: умова власника в запиті; адмін-група на рівні роутера | так | розділи 7–8 |
| Індивідуальне завдання: мін. 8 тестів, з них 4 перехресні: читання, зміна, видалення, колекція | так | розділ 9: 87 тестів, 13 перехресних |
| Вимога звіту 1: схема таблиць, поля, індекси, назва й id міграції | так | розділ 3 (`e434bedad223`) |
| Вимога звіту 2: перелік маршрутів з відповіддю на три питання аудиту | так | розділ 8 |
| Вимога звіту 3: параметри хешування, виміряний час, спосіб вимірювання | так | розділ 4 |
| Вимога звіту 4: час входу для існуючої й неіснуючої пошти до й після пустушки | так | розділ 5 |
| Вимога звіту 5: схема токенів, строки, payload, чому родина скасовується цілком | так | розділ 6 |
| Вимога звіту 6: вивід `pytest -q`, перелік перехресних тестів і дефектів | так | розділ 9, [pytest.txt](evidence/pytest.txt) |
| Вимога звіту 7: висновок про помилку навколо входу й що її приховувало | так | розділ 11 |

**Відповіді на питання вхідного контролю** (докладніше в [explain](../lab05-explain.md)):

1. Немає токена, прострочений або підпис не сходиться — **401** із `WWW-Authenticate: Bearer` (клієнт має
   отримати новий токен). Особу встановлено, але роль не дозволяє дію — **403** (повторний вхід нічого не змінить).
2. Сіль унікальна для кожного пароля: однакові паролі дають різні хеші, і заздалегідь пораховані (райдужні)
   таблиці та підбір «один раз для всіх» не працюють. Сіль не секрет, тож лежить у рядку хеша.
3. SHA-256 швидкий: на GPU мільярди спроб за секунду, тож сіль не рятує від підбору. Потрібен навмисно
   повільний алгоритм (Argon2id, bcrypt), який вимагає часу й пам'яті.
4. Заголовок і навантаження читає будь-хто (це base64, не шифрування). Третя частина — підпис: доводить, що
   токен видав власник ключа і вміст не змінено.
5. Бібліотека перевіряє `exp`. У коді `exp` ще й обов'язковий (`require`): токен без нього відхиляється, а не
   живе вічно.
6. Refresh зберігають у базі, щоб його можна було відкликати (видалити/скасувати). Access без стану: перевірка
   локальна, без звернення до сховища, але відкликати його не можна, тому він живе 15 хв.
7. Ідентифікатор власника береться з перевіреного токена (`user.id`). З тіла запиту його приймати не можна: клієнт
   створить об'єкт від імені іншого. У вхідних схемах поля власника немає взагалі (`extra="forbid"`).

**Чесні застереження.** (1) Роль `moderator`/`admin` через API не призначити, адміна ставлять в базі (розділ 7).
(2) Міграція видаляє заглушки ЛР4 разом з їхніми даними (розділ 3). (3) Обмеження частоти спроб входу немає, це
поза методичкою. (4) Скріншоти Swagger знято під час перевірки на сервісі з нуля (порт 8005, база з міграціями
гілки); токени на них замінено на `<токен>`.

## 1. Коміти

| Коміт | Що |
|---|---|
| [`b65848f`](https://github.com/ksusy/flashcards/commit/b65848f) | чекліст, залежності argon2-cffi, pyjwt, python-multipart |
| [`db0bec7`](https://github.com/ksusy/flashcards/commit/db0bec7) | `JWT_SECRET` і параметри Argon2 у Settings, `.env` генерує make, калібрування |
| [`06bff33`](https://github.com/ksusy/flashcards/commit/06bff33) | модель акаунта й `refresh_tokens`, третя міграція |
| [`ee8895b`](https://github.com/ksusy/flashcards/commit/ee8895b) | Argon2id і JWT, `/auth/register`, `/auth/token`, `/auth/me`, залежність «хто ти» |
| [`10ea407`](https://github.com/ksusy/flashcards/commit/10ea407) | вимір часу входу **до** хеша-пустушки |
| [`37ff0e9`](https://github.com/ksusy/flashcards/commit/37ff0e9) | хеш-пустушка, вимір **після** |
| [`315da97`](https://github.com/ksusy/flashcards/commit/315da97) | `/auth/refresh` з одноразовим обміном і скасуванням родини, `/auth/logout` |
| [`ebfa438`](https://github.com/ksusy/flashcards/commit/ebfa438) | ролі, фабрика `require_role`, `/admin` закритий на рівні роутера |
| [`51c94d7`](https://github.com/ksusy/flashcards/commit/51c94d7) | перехресні тести |
| [`eaac8ee`](https://github.com/ksusy/flashcards/commit/eaac8ee) | маскування пароля у відповіді 422 |
| [`b733fa0`](https://github.com/ksusy/flashcards/commit/b733fa0) | контракт: рядки `/auth`, правила 401/403/404, звірка з OpenAPI |
| [`5268ea9`](https://github.com/ksusy/flashcards/commit/5268ea9) | рев'ю: тест, що реєстрація не приймає `role`, `is_active`, `id` |
| [`c8ab55e`](https://github.com/ksusy/flashcards/commit/c8ab55e) | злиття виправлень ЛР3–ЛР4 (`lab-04`): DELETE 204 без `Content-Type`, тест сторінок без перетину |

## 2. Секрет підпису

`jwt_secret: SecretStr = Field(min_length=32)` у [app/core/config.py](../../app/core/config.py). Значення за
замовчуванням немає, тож застосунок без секрету не стартує. `hide_input_in_errors=True` не дає
закороткому секрету потрапити в текст помилки й журнал. Тести працюють зі своїм секретом
([tests/conftest.py](../../tests/conftest.py)), а не з робочим із `.env`. Протокол
([evidence/secret.txt](evidence/secret.txt)):

```text
$ uv run uvicorn app.main:app --port 8000 2>&1 | tail -n 3   # .env немає: JWT_SECRET= з .env.example, порожній
jwt_secret
  Value should have at least 32 items after validation, not 0 [type=too_short]
    For further information visit https://errors.pydantic.dev/2.14/v/too_short
$ JWT_SECRET=short uv run uvicorn app.main:app --port 8000 2>&1 | tail -n 4
pydantic_core._pydantic_core.ValidationError: 1 validation error for Settings
jwt_secret
  Value should have at least 32 items after validation, not 5 [type=too_short]
    For further information visit https://errors.pydantic.dev/2.14/v/too_short
$ uv run python -c "import secrets; print('JWT_SECRET=' + secrets.token_hex(32))" > .env
$ wc -c .env   # JWT_SECRET= (11) + 64 hex + \r\n (2: Python на Windows пише CRLF) = 77
77 .env
$ git check-ignore -v .env
.gitignore:5:.env	.env
$ git status --short .env   # порожньо: .env не потрапляє в git
```

Команда створення `.env` — рецепт цілі `.env` з [Makefile](../../Makefile), виконаний напряму: у Git Bash цієї
машини немає `make`.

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
`pw_hash` одразу `NOT NULL` без значення. На таблиці з трьома користувачами-заглушками з першої міграції (ЛР4)
це падає з `contains null values`. Крім того, autogenerate не бачить CHECK. Правки руками: колонка спершу NULL →
видалення заглушок без пароля (вхід тепер лише за паролем) → `NOT NULL` → `ck_users_role`.

**Міграція видаляє дані, і це свідоме рішення.** `DELETE FROM users WHERE pw_hash IS NULL` через
`ON DELETE CASCADE` прибирає й усі колоди, картки та спроби заглушок. `downgrade` повертає три заглушки, але не
їхні дані: щодо даних міграція незворотна. Для навчального стенда це прийнятно: заглушки існували лише для
заголовка `X-User-Id` з ЛР4, якого більше немає. Протокол на тимчасовій базі
([evidence/migration3.txt](evidence/migration3.txt), `\d` обох таблиць там повністю):

```text
$ uv run alembic upgrade cb661891c844   # схема ЛР4: три користувачі-заглушки без пароля
INFO  [alembic.runtime.migration] Running upgrade  -> f712be90b1a4, initial schema
INFO  [alembic.runtime.migration] Running upgrade f712be90b1a4 -> cb661891c844, deck card slots, attempts index
$ docker exec flashcards-db-1 psql -U app -d flashcards_l5 -c "insert into decks (owner_id, title, daily_goal, new_per_day) select id, 'колода ' || email, 20, 10 from users" -c "select (select count(*) from users) users, (select count(*) from decks) decks"
INSERT 0 3
 users | decks 
-------+-------
     3 |     3
(1 row)

$ uv run alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade cb661891c844 -> e434bedad223, accounts and refresh tokens
$ docker exec flashcards-db-1 psql -U app -d flashcards_l5 -c "select (select count(*) from users) users, (select count(*) from decks) decks"   # заглушки без пароля видалено, їхні колоди — каскадом
 users | decks 
-------+-------
     0 |     0
(1 row)

$ uv run alembic downgrade -1
INFO  [alembic.runtime.migration] Running downgrade e434bedad223 -> cb661891c844, accounts and refresh tokens
$ docker exec flashcards-db-1 psql -U app -d flashcards_l5 -c "select (select count(*) from users) users, (select count(*) from decks) decks"   # downgrade повертає заглушки, але не їхні колоди
 users | decks 
-------+-------
     3 |     0
(1 row)

$ uv run alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade cb661891c844 -> e434bedad223, accounts and refresh tokens
$ uv run alembic heads
e434bedad223 (head)
$ uv run alembic check
No new upgrade operations detected.
```

У `\d users` є `pw_hash character varying(200) not null` і немає колонки `salt`; у `\d refresh_tokens` —
`ix_refresh_tokens_family_id` (btree) і `uq_refresh_tokens_token_hash` (UNIQUE).

## 4. Реєстрація й параметри хешування

Argon2id (`argon2-cffi`), **`memory_cost=47104` KiB (46 МіБ), `time_cost=2`, `parallelism=1`**.

Як міряли: [scripts/argon2_calibrate.py](../../scripts/argon2_calibrate.py) для кожного набору параметрів
хешує пароль, потім 15 разів викликає `verify` і бере медіану `time.perf_counter()`
([evidence/argon2_calibrate.txt](evidence/argon2_calibrate.txt)):

```text
$ uv run python -m scripts.argon2_calibrate   # медіана 15 перевірок
memory_cost=65536 time_cost=3 parallelism=1: 248.5 ms
memory_cost=65536 time_cost=2 parallelism=1: 174.1 ms
memory_cost=47104 time_cost=2 parallelism=1: 120.3 ms
memory_cost=19456 time_cost=2 parallelism=1: 47.7 ms
```

Вибрано 120,3 мс — середина коридору 50–200 мс. `65536/3` (248,5 мс) виходить за межу: сотня одночасних
входів чекала б у черзі. `19456/2` (47,7 мс) — нижче межі. Перевірка займає процесор на ~0,1 с, тому
`hash_password` і `check_password` викликають Argon2 через `asyncio.to_thread`. Урок ЛР1: синхронна робота в
`async def` зупиняє цикл подій для всіх запитів. Під серією з 40 входів сторож циклу подій з ЛР1 (поріг
100 мс) не записав жодного «event loop blocked» ([evidence/watchdog.txt](evidence/watchdog.txt)):

```text
$ grep -c "event loop blocked" srv8000.log
0
$ grep -c "POST /api/v1/auth/token" srv8000.log   # усі входи цього запуску сервера, разом з mask.txt
42
```

Реєстрація ([evidence/register.txt](evidence/register.txt)): 201 і `Location`, у тілі немає ні пароля, ні
хеша; та сама пошта в іншому регістрі — 409; два акаунти з однаковим паролем мають різні хеші:

```text
$ curl -si -X POST localhost:8000/api/v1/auth/register -H 'Content-Type: application/json' -d '{"email":"petro@example.com","password":"secret-123"}'
HTTP/1.1 201 Created
date: Thu, 17 Dec 2026 00:53:32 GMT
server: uvicorn
content-length: 93
content-type: application/json
location: /api/v1/auth/me
x-process-time: 187.0

{"id":7,"email":"petro@example.com","role":"user","created_at":"2026-12-17T00:53:33.293854Z"}
$ curl -s -w ' %{http_code}\n' -X POST localhost:8000/api/v1/auth/register -H 'Content-Type: application/json' -d '{"email":"PETRO@example.com","password":"other-pass-1"}'   # та сама пошта в іншому регістрі
{"detail":"акаунт з такою поштою вже є"} 409
$ curl -s -o /dev/null -w '%{http_code}\n' -X POST localhost:8000/api/v1/auth/register -H 'Content-Type: application/json' -d '{"email":"maria@example.com","password":"secret-123"}'   # другий акаунт з тим самим паролем
201
$ docker exec flashcards-db-1 psql -U app -d flashcards_l5 -c "select email, pw_hash from users order by id"   # сіль усередині рядка: однаковий пароль — різні хеші
       email       |                                              pw_hash                                              
-------------------+---------------------------------------------------------------------------------------------------
 petro@example.com | $argon2id$v=19$m=47104,t=2,p=1$wpJe9slrdvG2D1ab00w3aw$L6zT4Ewld0s41v+SdjYGT9RzO5dS4heGYYHd9RZ5Uiw
 maria@example.com | $argon2id$v=19$m=47104,t=2,p=1$Z/fW9S9skwOHbGrp+5YjgQ$KAvDq6d32tYyprfLuzMgfTn3O3KMyTIIxJEU4H9QNiY
(2 rows)
```

409 дає унікальний індекс `uq_users_email`, а не попередній `SELECT`: між перевіркою і вставкою було б вікно.
Те саме перевіряють тести `test_duplicate_email_any_case_is_409` і `test_same_password_gives_different_hashes`.

## 5. Час відповіді входу до й після хеша-пустушки

[scripts/login_timing.py](../../scripts/login_timing.py): 20 пар запитів `POST /auth/token` з невірним
паролем по черзі для існуючої (`timing@example.com`) і неіснуючої пошти; сервер на :8000 з робочими
параметрами Argon2. Вимір «до» знято на коміті `10ea407`, «після» — на `37ff0e9`
([evidence/login_timing.txt](evidence/login_timing.txt)):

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
| до (ранній вихід, коли пошти немає) | 159,0 мс | 18,0 мс | ×8,8 |
| після (перевірка проти `DUMMY_HASH`) | 151,3 мс | 146,7 мс | 3,1 % |

Методичка допускає до 10 %. Повторний запуск на поточній гілці під час перевірки сторожа дав 129,3 і 129,9 мс
([evidence/watchdog.txt](evidence/watchdog.txt)).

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
| Відкликання | неможливе; 15 хв — найгірше вікно | позначка `revoked = true` на всю родину (рядки не видаляються) |

Декодування: `jwt.decode(..., algorithms=["HS256"], options={"require": ["sub", "exp", "typ"]})`. Білий
список не дає токену обрати алгоритм. `exp` обов'язковий, бо токен без нього був би вічним. Ловиться
`jwt.PyJWTError` — спільний предок помилок бібліотеки, а не `Exception`. Без перевірки `typ == "access"`
refresh, підписаний тим самим ключем, відкривав би API на 30 днів.

Протокол ([evidence/token.txt](evidence/token.txt); з відповідей `/api/v1/decks` там лишено рядок статусу,
`WWW-Authenticate` і тіло, токени при друку скорочено):

```text
$ curl -s -d 'username=petro@example.com&password=secret-123' localhost:8000/api/v1/auth/token > pair.json
$ python -c "import json; p=json.load(open('pair.json')); print({k: (v[:20] + '…' if k.endswith('_token') else v) for k, v in p.items()})"   # токени скорочено при друку
{'access_token': 'eyJhbGciOiJIUzI1NiIs…', 'refresh_token': 'eyJhbGciOiJIUzI1NiIs…', 'token_type': 'bearer', 'expires_in': 900}
$ uv run python -c "import jwt, sys; print(jwt.decode(sys.argv[1], options={'verify_signature': False}))" "$A"   # навантаження access
{'sub': '7', 'exp': 1797469725, 'typ': 'access'}
$ uv run python -c "import jwt, sys; print(jwt.decode(sys.argv[1], options={'verify_signature': False}))" "$R"   # навантаження refresh
{'sub': '7', 'exp': 1800060825, 'typ': 'refresh', 'jti': '8e467dcfefce7ad08e41150936cdcd95'}
$ curl -si localhost:8000/api/v1/decks   # без заголовка
HTTP/1.1 401 Unauthorized
www-authenticate: Bearer
{"detail":"Not authenticated"}

$ curl -si localhost:8000/api/v1/decks -H "Authorization: Bearer abc"
HTTP/1.1 401 Unauthorized
www-authenticate: Bearer
{"detail":"недійсний або прострочений access-токен"}

$ curl -si localhost:8000/api/v1/decks -H "Authorization: Bearer $R"
HTTP/1.1 401 Unauthorized
www-authenticate: Bearer
{"detail":"недійсний або прострочений access-токен"}

$ curl -si localhost:8000/api/v1/decks -H "Authorization: Bearer $A"
HTTP/1.1 200 OK
{"items":[],"total":0,"limit":20,"offset":0}

$ curl -s localhost:8000/openapi.json | python -c "import json,sys; print(json.load(sys.stdin)['components']['securitySchemes'])"   # кнопка Authorize у /docs
{'OAuth2PasswordBearer': {'type': 'oauth2', 'flows': {'password': {'scopes': {}, 'tokenUrl': '/api/v1/auth/token'}}}}
```

`"Not authenticated"` англійською — це текст самого FastAPI (`OAuth2PasswordBearer`, коли заголовка немає);
решту відмов пише сервіс. Змінні `$A` і `$R` беруться з `pair.json` (команда є в протоколі).

**Чому родина скасовується цілком.** Refresh одноразовий: обмін позначає `used_at` і видає нову пару в
тій самій родині. Повтор уже використаного токена означає, що одна й та сама послідовність токенів є у двох
сторін — у власника й у того, хто токен украв або відтворив запит. Сервер не знає, яка зі сторін
легітимна, а скасувавши лише повторений токен, залишив би злодію його нову пару. Тому гасне вся родина
(усі токени цього входу), і власник просто входить знову. Прострочений токен — звичайне завершення, 401
без скасування (тест `test_expired_refresh_is_401_without_revoking`).

Дві деталі реалізації:

- Обмін — один `UPDATE … WHERE token_hash = … AND used_at IS NULL AND NOT revoked AND expires_at > now()
  RETURNING` ([app/repositories/token.py:23-37](../../app/repositories/token.py)). Два паралельні обміни
  одного токена не отримають дві пари (той самий прийом, що й у гонці ЛР4).
- На повтор маршрут **повертає** `JSONResponse(401)`, а не кидає `HTTPException`. Виняток пройшов би
  через `get_session` і відкотив би транзакцію разом зі скасуванням родини. Мутацією перевірено, що тест
  `test_refresh_is_single_use_and_reuse_kills_family` це ловить: з `raise` друга пара отримує 200
  ([evidence/mutation.txt](evidence/mutation.txt), `assert 200 == 401`).

Протокол обміну ([evidence/refresh.txt](evidence/refresh.txt)):

```text
$ R1=$(curl -s -d 'username=petro@example.com&password=secret-123' localhost:8000/api/v1/auth/token | python -c "import json,sys; print(json.load(sys.stdin)['refresh_token'])")
$ curl -s -w '\n%{http_code}\n' -H 'Content-Type: application/json' -d "{\"refresh_token\":\"$R1\"}" localhost:8000/api/v1/auth/refresh > first.json; tail -1 first.json   # перший обмін
200
$ head -1 first.json | python -c "import json,sys; p=json.load(sys.stdin); print({k: (v[:20] + '…' if k.endswith('_token') else v) for k, v in p.items()})"   # нова пара, токени скорочено
{'access_token': 'eyJhbGciOiJIUzI1NiIs…', 'refresh_token': 'eyJhbGciOiJIUzI1NiIs…', 'token_type': 'bearer', 'expires_in': 900}
$ R2=$(head -1 first.json | python -c "import json,sys; print(json.load(sys.stdin)['refresh_token'])")
$ curl -s -w '\n%{http_code}\n' -H 'Content-Type: application/json' -d "{\"refresh_token\":\"$R1\"}" localhost:8000/api/v1/auth/refresh   # повтор $R1
{"detail":"недійсний refresh-токен"}
401
$ curl -s -w '\n%{http_code}\n' -H 'Content-Type: application/json' -d "{\"refresh_token\":\"$R2\"}" localhost:8000/api/v1/auth/refresh   # нова пара після повтору
{"detail":"недійсний refresh-токен"}
401
$ docker exec flashcards-db-1 psql -U app -d flashcards_l5 -c "select r.id, left(r.family_id::text, 8) as family, r.used_at is not null as used, r.revoked from refresh_tokens r join users u on u.id = r.user_id where u.email = 'petro@example.com' order by r.id"   # рядок 1 — інший вхід (token.txt), його родина не зачеплена
 id |  family  | used | revoked 
----+----------+------+---------
  1 | 0942291f | f    | f
  2 | 0fc2f232 | t    | t
  3 | 0fc2f232 | f    | t
(3 rows)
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
- moderator читає чужу колоду (200), але PATCH і DELETE чужої — 404 (колода лишається).

Роль `moderator` чи `admin` через API не призначити (див. розділ 8). Для демонстрації її ставлю в базі:
`docker exec flashcards-db-1 psql -U app -d flashcards -c "update users set role = 'admin' where email = '…'"`.

## 8. Аудит маршрутів

Умова власника — функція `owner_is(column, owner_id)` у
[app/repositories/common.py:5-7](../../app/repositories/common.py). Вона додає `column == owner_id` у `WHERE`
того самого запиту, поряд з умовою на id; `None` — без умови (персонал на читанні, admin на `/admin`).

| Маршрут | Хто викликає | Над чиїм об'єктом | Де умова власника |
|---|---|---|---|
| `POST /auth/register` | будь-хто | створює свій акаунт | — (ролі й `is_active` у схемі немає, `extra="forbid"`) |
| `POST /auth/token` | будь-хто | свій акаунт за паролем | — |
| `POST /auth/refresh` | власник refresh | своя родина | `app/repositories/token.py:28-31` (за хешем токена) |
| `POST /auth/logout` | власник refresh | своя родина | `app/repositories/token.py:40` (рядок за хешем) і `:44` (родина цього рядка) |
| `GET /auth/me` | user+ | себе | `app/api/deps.py:53-54` (id з токена) |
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
| `DELETE /admin/decks/{id}` | лише admin (роутер) | будь-яку | свідомо без умови: `app/api/admin.py:22` передає `None` у `deck.py:70` |
| `DELETE /admin/cards/{id}` | лише admin (роутер) | будь-яку | свідомо без умови: `app/api/admin.py:17` передає `None` у `card.py:56` |
| `GET /health` | будь-хто, без токена | об'єкта немає | — (стан процесу) |
| `GET /healthz` | будь-хто, без токена | об'єкта немає | — (стан бази, без даних користувачів) |
| `GET /sync`, `GET /async` | будь-хто, без токена | об'єкта немає | — (демо ЛР1: очікування 0,2 с) |
| `GET /hash`, `GET /hash-thread` | будь-хто, без токена | об'єкта немає | — (демо ЛР1: обчислення pbkdf2) |
| `GET /docs`, `GET /openapi.json` | будь-хто | документація | — |

Відповідь «над конкретним об'єктом» плюс «умови немає» трапляється лише в `/admin`, де це рішення ролі
admin, а не дефект. Шість службових маршрутів ЛР1 відкриті свідомо: вони не читають і не змінюють жодних
даних користувачів. `/hash` навантажує процесор, тому в бойовому розгортанні його слід закрити або прибрати;
у навчальному сервісі він лишається для вимірювань ЛР1.

**Чужий DELETE дає 404 (виправлено після першої здачі).** Методичка ЛР5 вимагає 404 на чужий об'єкт по кожному
одиничному маршруту, зокрема на видалення. Раніше DELETE чужого давав 204 без змін (ідемпотентність з ЛР3), що
суперечило ЛР5. Тепер `DELETE /decks/{id}` і `DELETE /cards/{id}` виконують той самий оператор з умовою власника;
якщо після нього рядок усе ще існує, він чужий і відповідь 404 (`foreign_404` у `app/api/deps.py`). Власний
повторний DELETE лишається 204 (ЛР3: кінцевий стан той самий), тож тест `test_delete_is_idempotent` не змінено.
Протокол: [evidence/delete_foreign.txt](evidence/delete_foreign.txt). Тести: `test_bob_cannot_delete_ann_object`
(404 і колода ann на місці), у `test_roles.py` moderator на чужій колоді теж 404.

**Застереження.** Методичка ЛР3 вимагає 204 на повтор, ЛР5 — 404 на чужий об'єкт, і однаковою відповіддю для
неіснуючого id (404) вони разом бути не можуть. Обрано сумісний варіант: існуючий чужий — 404, відсутній чи
вже видалений — 204. Побічний наслідок: за різницею 404/204 можна дізнатися, що id існує й належить комусь іншому;
повна відповідність ЛР5 («однаково для чужого й неіснуючого») зламала б ідемпотентний DELETE з ЛР3.

Ідентифікатора власника немає в жодній вхідній схемі: `DeckCreate`, `CardCreate`, `AttemptCreate` і
`Register` мають `extra="forbid"`. Тести: `test_owner_id_in_body_is_rejected`,
`test_register_rejects_privileged_fields`. Звірка таблиці контракту з OpenAPI — 21 маршрут `/api/v1`, усі
`ok`, `DIFF` немає ([evidence/contract.txt](evidence/contract.txt)).

## 9. Тести

```text
$ uv run pytest -q -p no:warnings   # -p no:warnings: без попередження httpx/starlette про застарілий TestClient
........................................................................ [ 82%]
...............                                                          [100%]
87 passed in 9.95s
```

Повний перелік — `pytest -v` у [evidence/pytest.txt](evidence/pytest.txt). Лінтер і типи —
[evidence/lint.txt](evidence/lint.txt): `ruff check`, `ruff format --check` і `mypy .` без зауважень.

Перехресні тести ([tests/test_cross.py](../../tests/test_cross.py)): ann створює, bob просить. Кожен ловить
відсутню умову власника в одному маршруті. Перевірено мутацією: коли `owner_is` завжди повертає `[]`,
падають усі 13 ([evidence/mutation.txt](evidence/mutation.txt): `13 failed`).

| Тест | Дефект, який ловить |
|---|---|
| `test_bob_cannot_read_ann_object[/decks/{deck}]` | `GET /decks/{id}` без умови власника → bob читає чужу колоду |
| `test_bob_cannot_read_ann_object[/decks/{deck}/cards]` | вкладений перелік без перевірки колоди → чужі картки |
| `test_bob_cannot_read_ann_object[/cards/{card}]` | `GET /cards/{id}` без JOIN на власника колоди |
| `test_bob_cannot_read_ann_object[/attempts/{attempt}]` | `GET /attempts/{id}` без `user_id` → чужий журнал |
| `test_bob_cannot_change_ann_object[PATCH-/decks/{deck}-body0]` | зміна чужої колоди |
| `test_bob_cannot_change_ann_object[PATCH-/cards/{card}-body1]` | зміна чужої картки |
| `test_bob_cannot_change_ann_object[POST-/decks/{deck}/cards-body2]` | додавання картки в чужу колоду (і зайняте чуже місце `card_slots`) |
| `test_bob_cannot_change_ann_object[POST-/attempts-body3]` | відповідь на чужу картку |
| `test_bob_cannot_delete_ann_object[/decks/{deck}]` | DELETE без умови власника в самому операторі → колода зникає |
| `test_bob_cannot_delete_ann_object[/cards/{card}]` | те саме для картки |
| `test_collections_are_disjoint_and_complete[decks]` | фільтр власника відсутній або в Python: множини ann і bob перетинаються або сума ≠ `count(*)` |
| `test_collections_are_disjoint_and_complete[cards]` | те саме для карток |
| `test_collections_are_disjoint_and_complete[attempts]` | те саме для спроб |

Інші тести авторизації: `test_bad_access_token_is_401` (без заголовка, `Bearer abc`, refresh замість access),
`test_deactivated_account_is_401_at_once`, `test_register_rejects_privileged_fields`, `test_roles.py`,
`test_no_token_is_401`.

## 10. Маскування пароля

Маршрути входу й реєстрації не пишуть тіло в журнал, пароль — `SecretStr` (не друкується в `repr`). Але
стандартна відповідь 422 FastAPI повертала введене значення в полі `input`, і пароль потрапляв у журнали
клієнтів і проксі. Обробник `RequestValidationError` у [app/main.py](../../app/main.py) замінює `input` на
`***` для полів з `password` у `loc` (тест `test_password_is_masked_in_422`). Протокол
([evidence/mask.txt](evidence/mask.txt)):

```text
# ДО: коміт 51c94d7 (до eaac8ee), той самий сервер на :8000
$ curl -s -X POST localhost:8000/api/v1/auth/register -H 'Content-Type: application/json' -d '{"email":"x@example.com","password":"short7"}'
{"detail":[{"type":"too_short","loc":["body","password"],"msg":"Value should have at least 8 items after validation, not 6","input":"short7","ctx":{"field_type":"Value","min_length":8,"actual_length":6}}]}

# ПІСЛЯ: гілка lab-05
$ curl -s -X POST localhost:8000/api/v1/auth/register -H 'Content-Type: application/json' -d '{"email":"x@example.com","password":"short7"}'
{"detail":[{"type":"too_short","loc":["body","password"],"msg":"Value should have at least 8 items after validation, not 6","input":"***","ctx":{"field_type":"Value","min_length":8,"actual_length":6}}]}
$ curl -s -o /dev/null -w '%{http_code}\n' -d 'username=petro@example.com&password=leaked-secret' localhost:8000/api/v1/auth/token
401
$ grep -c leaked-secret srv8000.log   # srv8000.log — stdout і stderr цього запуску uvicorn: пароля немає
0
$ grep auth/token srv8000.log   # у журналі доступу лише метод, шлях і код
INFO:     127.0.0.1:49342 - "POST /api/v1/auth/token HTTP/1.1" 422 Unprocessable Content
INFO:     127.0.0.1:54670 - "POST /api/v1/auth/token HTTP/1.1" 401 Unauthorized
```

## 11. Висновок

З чотирьох помилок навколо входу (різний текст, різний час, колонка salt, `except Exception` у декодуванні)
у власному коді знайшлася одна — **різний час відповіді**. Перша версія `login` виходила одразу, якщо пошти
немає: `if user is None: return None`. Текст відповіді був однаковий, тест на однакове тіло проходив, і
код виглядав правильно. Вимір показав інше: 18,0 мс для неіснуючої пошти проти 159,0 мс для існуючої. Таку
різницю майже в дев'ять разів (×8,8) видно навіть через мережу, тож маршрут входу працював як безкоштовна
перевірка «чи є такий акаунт».

Від тестів помилку приховувало те, що тести перевіряють *що* повертає сервер (код, тіло, заголовки), а не
*скільки* він думає. Перевірка відповіді не бачить гілки, яка пропускає дорогу операцію. Ловить її лише
вимір часу. Після хеша-пустушки різниця — 3,1 % (151,3 проти 146,7 мс).

Ще дві знахідки того самого класу «тихих» помилок: пароль повертався в тілі 422 (поле `input`), і не
було тесту, що реєстрація не приймає `role`. Обидві виправлено, на обидві є тести. Решта трьох помилок
відсутні за конструкцією: колонки `salt` немає (сіль усередині рядка Argon2id), ловиться `jwt.PyJWTError`,
а не `Exception`, тексти відмов однакові.

## 12. Скріншоти

Скріншоти термінала відтворюють файли з `evidence/`; скріншоти Swagger UI зняті на живому сервісі
(`uv run uvicorn app.main:app --port 8005`, PostgreSQL у docker, свіжа база з міграціями гілки).

![Swagger /docs: кнопка Authorize і закриті маршрути з замочками](screenshots/swagger_docs_authorize.png)

*Кнопка Authorize з'являється завдяки схемі `OAuth2PasswordBearer` (крок 5).*

![Swagger: вікно Authorize, вхід ann@example.com через форму OAuth2](screenshots/swagger_authorize_ann.png)

*Вхід через Authorize: поля `username`/`password` форми OAuth2, статус «Authorized».*

![Swagger: GET /auth/me без токена, 401 і www-authenticate: Bearer](screenshots/swagger_me_401_no_token.png)

*Без токена — 401 із `WWW-Authenticate: Bearer`.*

![Swagger: GET /auth/me під ann, 200](screenshots/swagger_me_200_ann.png)

*Після входу той самий запит дає 200 (відповідь без пароля й хеша).*

![Swagger: GET /decks/2 під власником, 200](screenshots/swagger_deck_200_owner.png)

*Власник читає свою колоду: 200.*

![Swagger: GET /decks/2 під іншим користувачем, 404](screenshots/swagger_deck_404_foreign.png)

*bob просить колоду ann: 404, не 403 і не 200 (авторизація на рівні об'єкта).*

![Swagger: DELETE /admin/decks/2 під звичайним користувачем, 403](screenshots/swagger_admin_403_user.png)

*Адмін-роутер закритий за замовчуванням: звичайний користувач отримує 403.*

![Живий протокол: реєстрація, 422 на owner_id, 404 для чужої колоди, 403/204 на /admin, logout, security в OpenAPI](screenshots/demo_live.png)

*[demo_live.txt](evidence/demo_live.txt): `owner_id` у тілі відхилено (422), чужа колода — 404, `/admin` — 403 для
user і 204 для admin, `logout` скасовує родину (`revoked = t`), у `openapi.json` закриті маршрути мають `security`.*

![Секрет: старт без JWT_SECRET падає, .env в .gitignore](screenshots/secret.png)

*Крок 1: застосунок без секрету (і з закоротким) не стартує; `git check-ignore -v .env`.*

![Міграція: upgrade, дані, downgrade, upgrade, alembic check](screenshots/migration3.png)

*Крок 2: міграція `e434bedad223`, `\d` таблиць, `downgrade -1` та `upgrade head`.*

![Калібрування Argon2id](screenshots/argon2_calibrate.png)

*Крок 3: медіана 15 перевірок для чотирьох наборів параметрів; вибрано 120,3 мс.*

![Реєстрація: 201, Location, 409, різні хеші](screenshots/register.png)

*Крок 3: відповідь без пароля й хеша, `$argon2id$v=19$m=…`, різні хеші для однакового пароля.*

![Час входу до й після хеша-пустушки](screenshots/login_timing.png)

*Крок 4: 159,0 проти 18,0 мс до пустушки; 151,3 проти 146,7 мс після.*

![Токени: пара, payload, 401 у трьох випадках, 200](screenshots/token.png)

*Кроки 4–5: payload `sub`, `exp`, `typ`; без токена, `Bearer abc` і refresh замість access — 401.*

![Refresh: одноразовий обмін і скасування родини](screenshots/refresh.png)

*Крок 6: перший обмін 200, повтор 401, нова пара теж 401, `revoked = t` по всій родині.*

![Маскування пароля у відповіді 422 і журналі](screenshots/mask.png)

*Пароль замінено на `***`, у журналі сервера його немає.*

![Сторож циклу подій](screenshots/watchdog.png)

*Argon2 в `asyncio.to_thread`: жодного «event loop blocked».*

![pytest: 87 passed і перелік тестів](screenshots/pytest.png)

*Крок 8: 87 passed, у переліку 13 перехресних тестів `test_cross.py`.*

![Мутаційна перевірка тестів](screenshots/mutation.png)

*Без умови власника падають усі 13 перехресних; з `raise` замість `return` падає тест refresh.*

![Звірка контракту з OpenAPI](screenshots/contract.png)

*21 маршрут `/api/v1`, усі збігаються з таблицею контракту.*

![ruff і mypy](screenshots/lint.png)

*`ruff check`, `ruff format --check` і `mypy .` без зауважень.*

![DELETE чужої колоди: 404, колода на місці, власний повтор 204](screenshots/delete_foreign.png)

*Крок 8: DELETE чужого об'єкта дає 404 і нічого не змінює; власний повторний DELETE лишається 204.*
