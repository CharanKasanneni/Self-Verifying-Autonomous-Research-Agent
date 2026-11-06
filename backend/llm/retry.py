"""Retry with doubling delays and requests-per-minute spacing."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable

from backend.llm.base import LLMClient, LLMResponse

MAX_RETRY_WAIT_S = 60.0


class RetryableError(Exception):
    """A transient failure (rate limit, connection, timeout, server error)."""

    def __init__(
        self, message: str = "", *, retry_after_s: float | None = None
    ) -> None:
        super().__init__(message)
        self.retry_after_s = retry_after_s


class ProviderConfigError(Exception):
    """The provider refuses the key, the access or the model (401, 403, 404).

    A retry cannot help. The run stops. The message holds only the error type
    and the status code, never the provider text, because it can hold key text.
    """


class RetryingLLM:
    def __init__(
        self,
        inner: LLMClient,
        *,
        max_retries: int = 4,
        base_delay_s: float = 2.0,
        rpm: int | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._inner = inner
        self._max_retries = max_retries
        self._base = base_delay_s
        self._gap = 60.0 / rpm if rpm else 0.0
        self._sleep = sleep
        self._clock = clock
        self._lock: asyncio.Lock | None = None
        self._lock_loop: asyncio.AbstractEventLoop | None = None
        self._last_start: float | None = None

    async def _gate(self) -> None:
        """Serialize call starts and keep a minimum gap between them."""
        loop = asyncio.get_running_loop()
        if self._lock is None or self._lock_loop is not loop:
            self._lock, self._lock_loop = asyncio.Lock(), loop
        async with self._lock:
            if self._gap and self._last_start is not None:
                wait = self._last_start + self._gap - self._clock()
                if wait > 0:
                    await self._sleep(wait)
            self._last_start = self._clock()

    async def aclose(self) -> None:
        """Close the inner client when it has a close method."""
        close = getattr(self._inner, "aclose", None)
        if close is not None:
            await close()

    async def complete(
        self, messages: list[dict[str, str]], *, model: str, json_mode: bool = False
    ) -> LLMResponse:
        attempt = 0
        while True:
            await self._gate()
            try:
                return await self._inner.complete(
                    messages, model=model, json_mode=json_mode
                )
            except RetryableError as e:
                if attempt >= self._max_retries:
                    raise
                delay = self._base * 2**attempt
                if e.retry_after_s is not None:
                    delay = min(max(delay, e.retry_after_s), MAX_RETRY_WAIT_S)
                await self._sleep(delay)
                attempt += 1
