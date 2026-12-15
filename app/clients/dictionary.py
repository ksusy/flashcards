# зовнішня межа: словник англійської dictionaryapi.dev (без ключа); у тестах підміняється
from typing import Protocol
from urllib.parse import quote

import httpx

BASE = "https://api.dictionaryapi.dev/api/v2/entries/en"


class Dictionary(Protocol):
    async def define(self, word: str) -> str | None: ...


class FreeDictionary:
    def __init__(self, timeout: float = 3.0) -> None:
        self.timeout = timeout  # чужий сервіс не тримає наш запит довше за 3 с

    async def define(self, word: str) -> str | None:
        # таймаут і збій мережі летять далі: обробник Exception віддає 503 з Retry-After
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(f"{BASE}/{quote(word)}")
        if response.status_code == 404:
            return None  # слова немає в словнику — це відповідь, а не збій
        response.raise_for_status()
        try:
            return str(response.json()[0]["meanings"][0]["definitions"][0]["definition"])
        except (ValueError, LookupError, TypeError) as exc:
            # чужий сервіс змінив формат: це збій залежності (503), а не баг нашого коду (500)
            raise httpx.DecodingError(
                "неочікувана відповідь словника", request=response.request
            ) from exc


def get_dictionary() -> Dictionary:
    return FreeDictionary()
