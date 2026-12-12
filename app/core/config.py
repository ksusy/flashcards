from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # .env.example дає безпечні значення для розробки, .env перекриває їх локально
    model_config = SettingsConfigDict(env_file=(".env.example", ".env"))

    app_name: str = Field(min_length=1)  # обов'язкове: без нього застосунок не стартує
