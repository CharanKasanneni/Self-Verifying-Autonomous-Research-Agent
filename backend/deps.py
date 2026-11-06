"""Dependency bundle passed to agent steps."""

from __future__ import annotations

from dataclasses import dataclass

from backend.config import Settings
from backend.llm.base import LLMClient
from backend.retrieval.base import Retriever


@dataclass
class Deps:
    llm: LLMClient
    retriever: Retriever
    settings: Settings
