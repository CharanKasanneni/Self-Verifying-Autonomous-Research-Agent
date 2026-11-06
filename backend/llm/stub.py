"""Deterministic stub LLM for tests."""

from __future__ import annotations

from collections.abc import Callable

from backend.llm.base import LLMResponse


class StubLLM:
    def __init__(
        self, responder: Callable[[list[dict], str], str], latency_s: float = 0.0
    ) -> None:
        self._responder = responder
        self._latency_s = latency_s
        self.calls: list[tuple[list[dict], str]] = []

    async def complete(
        self, messages: list[dict[str, str]], *, model: str, json_mode: bool = False
    ) -> LLMResponse:
        self.calls.append((messages, model))
        return LLMResponse(self._responder(messages, model), self._latency_s)

    def calls_for(self, task: str) -> int:
        """Count calls whose first message's first line is `TASK: <task>`."""
        n = 0
        for messages, _ in self.calls:
            if (
                messages
                and messages[0]["content"].split("\n", 1)[0].strip() == f"TASK: {task}"
            ):
                n += 1
        return n
