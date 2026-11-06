"""LLM response type and client protocol."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LLMResponse:
    text: str
    latency_s: float
    cached: bool = False


class LLMClient(Protocol):
    async def complete(
        self, messages: list[dict[str, str]], *, model: str, json_mode: bool = False
    ) -> LLMResponse: ...
