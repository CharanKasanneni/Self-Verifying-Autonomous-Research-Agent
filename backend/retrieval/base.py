"""Retriever protocol."""

from __future__ import annotations

from typing import Protocol

from backend.models import Passage


class Retriever(Protocol):
    async def search(self, query: str, k: int = 5) -> list[Passage]: ...
