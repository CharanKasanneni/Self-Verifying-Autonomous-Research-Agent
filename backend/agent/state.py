"""LangGraph state for the research agent."""

from __future__ import annotations

from typing import TypedDict

# Imported at runtime (not under TYPE_CHECKING): LangGraph resolves these
# annotations when the StateGraph is built.
from backend.agent.evidence import EvidenceStore
from backend.models import Claim, Contradiction, ResearchResult, Status


class AgentState(TypedDict):
    question: str
    # Queries the next `research` node run will search; empty means "no more".
    subqueries: list[str]
    store: EvidenceStore
    gap_round: int
    verify_loop: int
    short_answer: str
    claims: list[Claim]
    contradictions: list[Contradiction]
    status: Status
    trace: list[dict]
    # PLAN_GAP: not in the brief's field list. The finalize node "builds the
    # result"; this key carries it out of the graph. None until finalize runs.
    result: ResearchResult | None
    # PLAN_GAP (review C): passages the last research run added to the store;
    # a verify-triggered run that adds none goes to finalize, not write.
    last_added: int


def initial_state(question: str) -> AgentState:
    return AgentState(
        question=question,
        subqueries=[],
        store=EvidenceStore(),
        gap_round=0,
        verify_loop=0,
        short_answer="",
        claims=[],
        contradictions=[],
        status=Status.ABSTAINED,
        trace=[],
        result=None,
        last_added=0,
    )
