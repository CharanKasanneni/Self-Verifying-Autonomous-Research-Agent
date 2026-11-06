"""Live search with the Wikipedia API."""

from __future__ import annotations

import httpx

from backend.fetch.fetcher import USER_AGENT
from backend.models import Passage
from backend.retrieval.chunk import to_passages

_TIMEOUT_S = 10.0


class WikipediaRetriever:
    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        lang: str = "en",
        *,
        user_agent: str = USER_AGENT,
    ) -> None:
        self._transport = transport
        self._lang = lang
        self._user_agent = user_agent

    async def search(self, query: str, k: int = 5) -> list[Passage]:
        """Return at most `k` passages. Network and HTTP errors are not caught."""
        if k <= 0:
            return []
        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": query,
            "gsrlimit": str(k),
            "prop": "extracts|info",
            "exlimit": "max",
            "exintro": "1",
            "explaintext": "1",
            "inprop": "url",
            "format": "json",
        }
        async with httpx.AsyncClient(
            transport=self._transport,
            timeout=_TIMEOUT_S,
            headers={"User-Agent": self._user_agent},
        ) as client:
            r = await client.get(
                f"https://{self._lang}.wikipedia.org/w/api.php", params=params
            )
            r.raise_for_status()
            data = r.json()
        pages = (data.get("query") or {}).get("pages") or {}
        out: list[Passage] = []
        for page in sorted(pages.values(), key=lambda p: p.get("index", 0)):
            text = page.get("extract") or ""
            url = page.get("fullurl") or ""
            if not text.strip() or not url:
                continue
            out.extend(to_passages(page.get("title", ""), url, text))
            if len(out) >= k:
                break
        return out[:k]
