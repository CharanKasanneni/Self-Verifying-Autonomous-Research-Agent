"""Try search providers in order. Use the first one that gives passages."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence

from backend.config import ConfigError, Settings
from backend.fetch.fetcher import PageFetcher, user_agent
from backend.models import Passage
from backend.retrieval.base import Retriever
from backend.retrieval.duckduckgo import DuckDuckGoRetriever
from backend.retrieval.tavily import TavilyRetriever
from backend.retrieval.wikipedia import WikipediaRetriever

PROVIDER_TIMEOUT_S = 20.0


class ChainRetriever:
    def __init__(self, providers: Sequence[tuple[str, Retriever]]) -> None:
        self.providers = list(providers)
        # One entry for each search call: the provider that answered, or "none".
        self.used: list[str] = []
        # Entries "<name>: <ExceptionType>". The message text is not kept.
        self.failures: list[str] = []

    async def search(self, query: str, k: int = 5) -> list[Passage]:
        for name, provider in self.providers:
            try:
                async with asyncio.timeout(PROVIDER_TIMEOUT_S):
                    passages = await provider.search(query, k)
            except Exception as exc:  # noqa: BLE001 - any provider error means "try the next"
                self.failures.append(f"{name}: {type(exc).__name__}")
                continue
            if passages:
                self.used.append(name)
                return passages
        self.used.append("none")
        return []


def build_retriever(settings: Settings, fetcher: PageFetcher) -> ChainRetriever:
    """Make a chain in the order of `settings.search_providers`."""
    providers: list[tuple[str, Retriever]] = []
    for name in settings.search_providers:
        if name == "wikipedia":
            if not settings.search_contact:
                raise ConfigError(
                    "SEARCH_CONTACT is required when SEARCH_PROVIDERS has wikipedia. "
                    "Wikipedia refuses requests without contact details. "
                    "Set a URL or an email in .env."
                )
            ua = user_agent(settings.search_contact)
            providers.append((name, WikipediaRetriever(user_agent=ua)))
        elif name == "tavily":
            providers.append((name, TavilyRetriever(settings.tavily_api_key)))
        elif name == "duckduckgo":
            providers.append((name, DuckDuckGoRetriever(fetcher)))
        else:
            raise ValueError(f"unknown search provider: {name}")
    return ChainRetriever(providers)
