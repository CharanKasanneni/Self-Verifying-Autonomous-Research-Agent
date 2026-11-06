"""Live search with DuckDuckGo. Result pages are fetched for full text."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from itertools import zip_longest

from backend.fetch.fetcher import PageFetcher
from backend.models import Passage
from backend.retrieval.chunk import to_passages

PAGE_TIMEOUT_S = 12.0


def _default_text_search(query: str, k: int) -> list[dict]:
    # Import here so that tests and other providers do not need the network library.
    from ddgs import DDGS

    return list(DDGS().text(query, max_results=k))


class DuckDuckGoRetriever:
    def __init__(
        self,
        fetcher: PageFetcher,
        text_search: Callable[[str, int], list[dict]] | None = None,
    ) -> None:
        self._fetcher = fetcher
        self._text_search = text_search or _default_text_search

    async def _passages(self, result: dict) -> list[Passage]:
        title = result.get("title") or ""
        url = result.get("href") or ""
        if not url:
            return []
        try:
            async with asyncio.timeout(PAGE_TIMEOUT_S):
                text = await self._fetcher.fetch_text(url)
        except TimeoutError:
            # A slow page must not lose the other results. Use the snippet.
            text = None
        if not text or not text.strip():
            text = result.get("body") or ""
        return to_passages(title, url, text)

    async def search(self, query: str, k: int = 5) -> list[Passage]:
        """Return at most `k` passages. Search errors are not caught.

        A page that cannot be fetched gives one passage from the result snippet.
        """
        if k <= 0:
            return []
        results = await asyncio.to_thread(self._text_search, query, k)
        groups = await asyncio.gather(*(self._passages(r) for r in results))
        # Take one passage from each result in turn, so one long page cannot
        # fill all k places.
        out: list[Passage] = []
        for row in zip_longest(*groups):
            out.extend(p for p in row if p is not None)
            if len(out) >= k:
                break
        return out[:k]
