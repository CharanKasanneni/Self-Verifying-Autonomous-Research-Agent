"""OpenAI-compatible chat client (Groq, Gemini, Ollama, ...)."""

from __future__ import annotations

import time
from typing import Any

import openai

from backend.llm.base import LLMResponse
from backend.llm.retry import ProviderConfigError, RetryableError

_RETRYABLE = (
    openai.RateLimitError,
    openai.APIConnectionError,
    openai.APITimeoutError,
    openai.InternalServerError,
)

# A bad key, no access, or an unknown model. These stop the run.
_CONFIG = (
    openai.AuthenticationError,
    openai.PermissionDeniedError,
    openai.NotFoundError,
)


def _retry_after(e: Exception) -> float | None:
    resp = getattr(e, "response", None)
    raw = resp.headers.get("retry-after") if resp is not None else None
    try:
        return float(raw) if raw is not None else None
    except ValueError:
        return None


class OpenAICompatClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout_s: float = 60.0,
        client: Any = None,
        *,
        reasoning_effort: str | None = None,
    ) -> None:
        # None: the request has no reasoning_effort key.
        self._reasoning_effort = reasoning_effort
        self._client = client or openai.AsyncOpenAI(
            base_url=base_url or None,
            api_key=api_key or "none",
            timeout=timeout_s,
            max_retries=0,
        )

    async def aclose(self) -> None:
        """Close the HTTP client. Call it before the event loop ends."""
        await self._client.close()

    async def complete(
        self, messages: list[dict[str, str]], *, model: str, json_mode: bool = False
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": 0,
        }
        if self._reasoning_effort is not None:
            kwargs["reasoning_effort"] = self._reasoning_effort
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        start = time.monotonic()
        try:
            resp = await self._client.chat.completions.create(**kwargs)
        except openai.BadRequestError as e:
            # Groq json_validate_failed: let the JSON retry handle it.
            # Other bad requests (for example, an unknown parameter) propagate.
            if json_mode and e.code == "json_validate_failed":
                return LLMResponse("", time.monotonic() - start)
            raise
        except _CONFIG as e:
            # Keep only the type and the status. Do not chain the provider text.
            raise ProviderConfigError(
                f"{type(e).__name__} (status {e.status_code})"
            ) from None
        except _RETRYABLE as e:
            raise RetryableError(type(e).__name__, retry_after_s=_retry_after(e)) from e
        text = resp.choices[0].message.content or ""
        return LLMResponse(text, time.monotonic() - start)
