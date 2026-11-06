"""Call-counting wrapper for LLM clients."""

from __future__ import annotations

import time

from backend.llm.base import LLMClient, LLMResponse


class CountingLLM:
    def __init__(self, inner: LLMClient) -> None:
        self._inner = inner
        self.calls: int = 0
        self.cache_hits: int = 0
        self.latency_s: float = 0.0

    async def complete(
        self, messages: list[dict[str, str]], *, model: str, json_mode: bool = False
    ) -> LLMResponse:
        start = time.monotonic()
        resp: LLMResponse | None = None
        try:
            resp = await self._inner.complete(
                messages, model=model, json_mode=json_mode
            )
            return resp
        finally:
            self.calls += 1
            if resp is None:
                self.latency_s += time.monotonic() - start
            else:
                self.latency_s += resp.latency_s
                if resp.cached:
                    self.cache_hits += 1
