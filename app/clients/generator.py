# зовнішня межа ЛР9: картки з тексту матеріалу; з LLM_API_KEY — модель Claude, без ключа — заглушка
import re
from typing import Protocol

import anthropic
from pydantic import BaseModel, Field

from app.core.config import settings

MODEL = "claude-opus-5-5"
PROMPT = (
    "Склади картки для вивчення з матеріалу нижче: питання на лицьовому боці (front), коротка "
    "відповідь на звороті (back). Не більше {limit} карток, без повторів, мовою матеріалу.\n\n"
)


class CardDraft(BaseModel):
    front: str = Field(min_length=1, max_length=300)
    back: str = Field(min_length=1, max_length=1000)


class Drafts(BaseModel):
    cards: list[CardDraft]


class GenerationRefused(Exception):
    """Постійна відмова: повтор не допоможе, задача стає failed."""


class Generator(Protocol):
    async def generate(self, text: str, limit: int) -> list[CardDraft]: ...


class StubGenerator:
    # без ключа: рядки «термін — пояснення» (або «:»), детерміновано й миттєво
    async def generate(self, text: str, limit: int) -> list[CardDraft]:
        drafts = []
        for line in text.splitlines():
            parts = [p.strip() for p in re.split(r"\s+[—–-]\s+|:\s+", line, maxsplit=1)]
            if len(parts) == 2 and all(parts):
                drafts.append(CardDraft(front=parts[0][:300], back=parts[1][:1000]))
        return drafts[:limit]


class ClaudeGenerator:
    def __init__(self, api_key: str) -> None:
        # SDK сам повторює 429/5xx (max_retries); тайм-аут — щоб не тримати робітника вічно
        self.client = anthropic.AsyncAnthropic(api_key=api_key, timeout=120.0, max_retries=2)

    async def generate(self, text: str, limit: int) -> list[CardDraft]:
        response = await self.client.messages.parse(
            model=MODEL,
            max_tokens=16000,
            messages=[{"role": "user", "content": PROMPT.format(limit=limit) + text}],
            output_format=Drafts,
        )
        if response.stop_reason == "refusal" or response.parsed_output is None:
            raise GenerationRefused(f"модель відмовила: stop_reason={response.stop_reason}")
        return response.parsed_output.cards[:limit]


def get_generator() -> Generator:
    key = settings.llm_api_key.get_secret_value()
    return ClaudeGenerator(key) if key else StubGenerator()
