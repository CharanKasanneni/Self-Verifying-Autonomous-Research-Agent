"""Core data types shared across the research agent."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ClaimLabel(str, Enum):
    SUPPORTED = "supported"
    NOT_SUPPORTED = "not_supported"
    CONTRADICTED = "contradicted"


class Status(str, Enum):
    ANSWERED = "answered"
    ABSTAINED = "abstained"
    PARTIAL = "partial"
    ERROR = "error"


def passage_id(title: str, text: str) -> str:
    """Return a short stable id for a passage."""
    return hashlib.sha1(f"{title}\n{text}".encode()).hexdigest()[:12]


@dataclass(frozen=True)
class Passage:
    id: str
    text: str
    source: str
    title: str = ""


@dataclass
class Claim:
    text: str
    passage_ids: list[str]
    label: ClaimLabel | None = None
    rationale: str = ""


@dataclass(frozen=True)
class Contradiction:
    passage_a: str
    passage_b: str
    description: str


@dataclass
class ResearchResult:
    question: str
    status: Status
    answer: str = ""
    short_answer: str = ""
    claims: list[Claim] = field(default_factory=list)
    passages: list[Passage] = field(default_factory=list)
    contradictions: list[Contradiction] = field(default_factory=list)
    llm_calls: int = 0
    llm_latency_s: float = 0.0
    wall_s: float = 0.0
    error: str = ""
    trace: list[dict] = field(default_factory=list)
    llm_cache_hits: int = 0

    def to_dict(self) -> dict:
        """JSON-serialisable dict (enums become their string values)."""
        return {
            "question": self.question,
            "status": self.status.value,
            "answer": self.answer,
            "short_answer": self.short_answer,
            "claims": [
                {
                    "text": c.text,
                    "passage_ids": list(c.passage_ids),
                    "label": c.label.value if c.label is not None else None,
                    "rationale": c.rationale,
                }
                for c in self.claims
            ],
            "passages": [
                {"id": p.id, "text": p.text, "source": p.source, "title": p.title}
                for p in self.passages
            ],
            "contradictions": [
                {
                    "passage_a": x.passage_a,
                    "passage_b": x.passage_b,
                    "description": x.description,
                }
                for x in self.contradictions
            ],
            "llm_calls": self.llm_calls,
            "llm_latency_s": self.llm_latency_s,
            "wall_s": self.wall_s,
            "error": self.error,
            "trace": list(self.trace),
            "llm_cache_hits": self.llm_cache_hits,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ResearchResult:
        return cls(
            question=d["question"],
            status=Status(d["status"]),
            answer=d.get("answer", ""),
            short_answer=d.get("short_answer", ""),
            claims=[
                Claim(
                    c["text"],
                    list(c["passage_ids"]),
                    ClaimLabel(c["label"]) if c.get("label") is not None else None,
                    c.get("rationale", ""),
                )
                for c in d.get("claims", [])
            ],
            passages=[
                Passage(p["id"], p["text"], p["source"], p.get("title", ""))
                for p in d.get("passages", [])
            ],
            contradictions=[
                Contradiction(x["passage_a"], x["passage_b"], x["description"])
                for x in d.get("contradictions", [])
            ],
            llm_calls=d.get("llm_calls", 0),
            llm_latency_s=d.get("llm_latency_s", 0.0),
            wall_s=d.get("wall_s", 0.0),
            error=d.get("error", ""),
            trace=list(d.get("trace", [])),
            llm_cache_hits=d.get("llm_cache_hits", 0),
        )
