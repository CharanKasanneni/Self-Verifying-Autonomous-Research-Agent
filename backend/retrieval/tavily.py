"""Live search with the Tavily API."""

from __future__ import annotations

import httpx

from backend.models import Passage
from backend.retrieval.chunk import to_passages

_TIMEOUT_S = 10.0


class TavilyRetriever:
    def __init__(
        self, api_key: str, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._api_key = api_key
        self._transport = transport

    def __repr__(self) -> str:
        return "TavilyRetriever()"

    async def search(self, query: str, k: int = 5) -> list[Passage]:
        """Return at most `k` passages. Network and HTTP errors are not caught.

        The key goes only in the request header. The HTTP error text from httpx
        holds the URL and status, not the header.
        """
        if k <= 0:
            return []
        body = {"query": query, "max_results": k, "search_depth": "basic"}
        async with httpx.AsyncClient(
            transport=self._transport, timeout=_TIMEOUT_S
        ) as client:
            r = await client.post(
                "https://api.tavily.com/search",
                json=body,
                headers={"Authorization": f"Bearer {self._api_key}"},
            )
            r.raise_for_status()
            data = r.json()
        out: list[Passage] = []
        for item in data.get("results") or []:
            text = item.get("content") or ""
            url = item.get("url") or ""
            if not text.strip() or not url:
                continue
            out.extend(to_passages(item.get("title", ""), url, text))
            if len(out) >= k:
                break
        return out[:k]
