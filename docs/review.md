# Документ очима чужого розробника (ЛР7)

Знімок на початку ЛР7: `spec.json` (`uv run python -m scripts.dump_spec`), 32 операції, `info.version` = `0.1.0`, `servers` немає.
Наприкінці: 26 операцій (службові прибрано), `info.version` = `1.7.0`.
Питання, які людина з одним лише документом мусила б поставити авторові, і де документ на них відповідає.
«Доробка» — ще не закрито.

| # | Питання читача | Де закрито в документі |
|---|---|---|
| 1 | Яка версія API? `0.1.0` — це чернетка чи реліз? | `info.version` = `1.7.0` (app/docs.py), журнал змін — docs/CHANGELOG.md |
| 2 | На який хост слати запити? «Try it out» іде в `/` поточної сторінки. | `servers`: `/` (той самий хост) і `http://localhost:8000` (`make run`). Публічна адреса — **доробка ЛР10** |
| 3 | З чого почати: як отримати токен і що з ним робити? | `info.description` («Почніть тут») і опис тегу `auth`; кнопка Authorize (`OAuth2PasswordBearer`) |
| 4 | Чому колоди в розділі «decks v1 (застаріла)» і «decks v2» — яку брати новому клієнту? | описи тегів `decks_v2` («для нових клієнтів») і `decks` («застаріла, вимкнення 30.06.2027»), `deprecated: true` |
| 5 | Що таке `card_slots`, `cards_count`, `settings`, `archived_at` — звідки беруться значення? | `description` полів у схемах (`card_slots`, `cards_count`, `archived_at`) і опис тегу `cards`; `settings` — приклад у схемі |
| 6 | Чому методи клієнта зватимуться `remove_card_api_v1_admin_cards__card_id__delete`? | правило operationId `{тег}_{функція}`: `admin_remove_card`, `decks_v2_create` |
| 7 | Що означають `/sync`, `/async`, `/hash`, `/hash-thread` і чи їх можна кликати в бою? | прибрано з документа (`include_in_schema=False`) і закрито залежністю `require_role(Role.admin)` з ЛР5: аноніму 401, іншим ролям 403 |
| 8 | Які значення має `sort` і за чим сортується за замовчуванням? | `description` параметра `sort` і операцій списку: за замовчуванням `created_at`, хвіст — `id` |
| 9 | Що робить `Idempotency-Key` і що буде на повтор з іншим тілом? | `description` операції `attempts_create`, названі приклади, опис тегу `attempts` |
| 10 | Що дає `DELETE` чужої колоди й повтор власного `DELETE`? | `info.description` («Чуже не видно») і `description` операцій `*_remove` |
| 11 | Що буде з картками, якщо колоду заархівувати? Чи можна їх видаляти? | `description` операцій `cards_create_in_deck`, `cards_update`, `cards_remove` (409 `deck-archived`; видаляти можна) |
| 12 | Який приклад тіла можна просто скопіювати в curl? Згенеровані `"string"` і `0` не проходять перевірку. | приклади на кожній схемі тіла (`json_schema_extra`) і названі приклади; tests/test_examples.py |
| 13 | Як оновлювати токен і що означає 401 після повторного refresh? | `description` операції `auth_refresh` і `info.description` |
| 14 | Які коди помилок бувають і як їх розрізняти в коді клієнта? | схема `Problem` у кожній відповіді 4xx; каталог — docs/errors.md (посилання в `info.description`); опис 409 перелічує види |
| 15 | Що повертає `/auth/token` у разі невірного пароля і чи можна відрізнити «немає пошти»? | `description` операції `auth_login`: однакова відповідь 401 |

## Правило назв операцій (заморожене з першою генерацією клієнта)

`operationId = {перший тег}_{назва функції маршруту}`, задано один раз у `FastAPI(generate_unique_id_function=...)`.
Функції маршрутів названі дією (`list_all`, `read`, `create`, `update`, `remove`, `create_in_deck`).
Тег стає модулем клієнта, operationId — назвою функції: `flashcards_client.api.decks_v2.decks_v2_create`,
`flashcards_client.api.cards.cards_list_all`, `flashcards_client.api.auth.auth_login`.
Перейменування функції чи тегу після публікації клієнта — несумісна зміна для споживачів.
