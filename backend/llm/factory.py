"""Compose the production LLM stack."""

from __future__ import annotations

from backend.config import Settings
from backend.llm.base import LLMClient
from backend.llm.budget import BudgetLLM
from backend.llm.cache import CachedLLM
from backend.llm.openai_compat import OpenAICompatClient
from backend.llm.retry import RetryingLLM


def build_llm(settings: Settings, *, inner: LLMClient | None = None) -> LLMClient:
    """CachedLLM(RetryingLLM(BudgetLLM(inner or OpenAICompatClient))).

    Budget sits inside the retry layer so every provider attempt counts.
    """
    base = inner or OpenAICompatClient(
        settings.llm_base_url,
        settings.llm_api_key,
        reasoning_effort=settings.reasoning_effort,
    )
    budget = BudgetLLM(
        base,
        daily_limit=settings.daily_call_budget,
        state_path=settings.cache_dir / "budget_state.json",
    )
    retrying = RetryingLLM(budget, max_retries=settings.max_retries, rpm=settings.rpm)
    # Replies from different reasoning efforts must not share cache entries.
    variant = (
        f"reasoning_effort={settings.reasoning_effort}"
        if settings.reasoning_effort
        else ""
    )
    return CachedLLM(retrying, settings.cache_dir, variant=variant)
