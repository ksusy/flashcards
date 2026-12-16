from datetime import UTC, datetime

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # .env.example дає безпечні значення для розробки, .env перекриває їх локально
    # hide_input_in_errors: закороткий секрет не потрапить у текст помилки й журнал
    model_config = SettingsConfigDict(env_file=(".env.example", ".env"), hide_input_in_errors=True)

    app_name: str = Field(min_length=1)  # обов'язкове: без нього застосунок не стартує
    database_url: str = Field(min_length=1)
    db_echo: bool = False  # SQL у журнал лише для розробки й вимірювань
    log_level: str = "INFO"
    # /metrics лише з Authorization: Bearer <METRICS_TOKEN>; порожній — маршрут вимкнено (404)
    metrics_token: SecretStr = SecretStr("")
    # пауза між зняттям готовності й закриттям пулу: хвіст запитів дотягується без 5xx
    shutdown_grace: float = 2.0
    # секрет підпису JWT: у .env.example лише ім'я, значення генерує make (32 випадкові байти)
    jwt_secret: SecretStr = Field(min_length=32)
    # Argon2id: ~124 мс на перевірку на машині вимірювання (scripts/argon2_calibrate.py)
    argon2_memory_cost: int = 47104  # KiB
    argon2_time_cost: int = 2
    # базова адреса типів помилок — властивість розгортання, класи винятків знають лише хвіст
    errors_base_uri: str = "https://flashcards.example/problems"
    redis_url: str = "redis://localhost:6390/0"
    # ключ моделі для генерації карток; порожній — заглушка, тести й чистий клон його не потребують
    llm_api_key: SecretStr = SecretStr("")
    # вимірювальні маршрути ЛР1 (/sync, /async, /hash, /hash-thread): лише для відтворення вимірів
    lab1_routes: bool = False
    # після цієї дати /api/v1/decks віддає 410 Gone з адресою v2
    v1_decks_sunset: datetime = datetime(2027, 6, 30, 23, 59, 59, tzinfo=UTC)


settings = Settings()  # падає на старті, якщо бракує обов'язкової змінної
