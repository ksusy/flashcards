# Критичний шлях

Маршрути, де помилка коштує даних або доступу. Кожен покрито наскрізним тестом із чотирма групами
тверджень: код стану, склад полів (`set(body) == {...}`), обіцяний заголовок, побічний результат у базі
окремим запитом.

| Маршрут | Чого коштує помилка | Тест |
|---|---|---|
| `POST /api/v1/decks/{id}/cards` | лічильник `card_slots` розходиться з карткам: ліміт обходиться або місця губляться | `e2e/test_critical.py::test_add_card_takes_slot_and_is_readable`, `db/test_race.py::test_last_slot_goes_to_one_of_two` |
| `DELETE /api/v1/cards/{id}` | місце не повертається в колоду — ліміт вичерпується назавжди | `e2e/test_critical.py::test_delete_card_returns_slot_twice_204` |
| `POST /api/v1/attempts` з `Idempotency-Key` | повтор після обриву зв'язку дублює запис журналу — статистика навчання хибна | `e2e/test_critical.py::test_answer_is_recorded_once`, `db/test_race.py::test_parallel_retry_with_same_key_gets_first_attempt` |
| `DELETE /api/v1/decks/{id}` | залишаються картки й спроби без колоди або видаляється чужа колода | `e2e/test_critical.py::test_delete_deck_cascades_and_repeats_204`, `e2e/test_cross.py` |
| `PATCH /api/v1/decks/{id}` (`archived`) | заархівована колода приймає нові картки й відповіді | `e2e/test_critical.py::test_archive_freezes_deck` |
| `POST /api/v1/auth/refresh` | украдений refresh живе 30 днів поруч із власником | `e2e/test_auth.py::test_refresh_is_single_use_and_reuse_kills_family` |
| `GET/PATCH/DELETE` з id чужого об'єкта | читач бачить чи змінює чужі колоди, картки, спроби | `e2e/test_access.py` (матриця), `e2e/test_cross.py` |

`GET /health` і `/healthz` у списку немає: помилка там не коштує даних.
