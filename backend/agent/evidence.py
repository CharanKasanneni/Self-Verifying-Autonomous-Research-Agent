"""Evidence store: de-duplicated passages in insertion order."""

from __future__ import annotations

from collections.abc import Iterable

from backend.models import Passage


class EvidenceStore:
    def __init__(self) -> None:
        self._by_id: dict[str, Passage] = {}

    def add(self, passages: Iterable[Passage]) -> int:
        n = 0
        for p in passages:
            if p.id not in self._by_id:
                self._by_id[p.id] = p
                n += 1
        return n

    def get(self, pid: str) -> Passage | None:
        return self._by_id.get(pid)

    def all(self) -> list[Passage]:
        return list(self._by_id.values())

    def ids(self) -> set[str]:
        return set(self._by_id)

    def __len__(self) -> int:
        return len(self._by_id)
