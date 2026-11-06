"""In-memory BM25 retriever over a local passage corpus."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path

from rank_bm25 import BM25Plus

from backend.models import Passage

_TOKEN = re.compile(r"\w+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


class LocalCorpusRetriever:
    def __init__(self, passages: Sequence[Passage]) -> None:
        self._passages = list(passages)
        docs = [_tokenize(p.text) for p in self._passages]
        self._tokens = [set(d) for d in docs]
        # BM25Plus (unlike Okapi, never zero/negative IDF on tiny corpora) cannot be built on an empty corpus.
        self._bm25: BM25Plus | None = BM25Plus(docs) if docs else None

    @classmethod
    def from_jsonl(cls, path: Path) -> LocalCorpusRetriever:
        passages: list[Passage] = []
        with Path(path).open(encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                d = json.loads(line)
                passages.append(
                    Passage(d["id"], d["text"], d.get("source", ""), d.get("title", ""))
                )
        return cls(passages)

    async def search(self, query: str, k: int = 5) -> list[Passage]:
        q = _tokenize(query)
        if not q or self._bm25 is None or k <= 0:
            return []
        scores = self._bm25.get_scores(q)
        qset = set(q)
        hits = [i for i in range(len(self._passages)) if qset & self._tokens[i]]
        hits.sort(key=lambda i: (-float(scores[i]), self._passages[i].id))
        return [self._passages[i] for i in hits[:k]]
