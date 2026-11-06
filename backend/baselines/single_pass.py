"""Single-pass RAG baseline: one search, one write."""

from __future__ import annotations

from backend.agent.steps import write_claims
from backend.deps import Deps
from backend.models import ResearchResult, Status


async def single_pass(question: str, deps: Deps) -> ResearchResult:
    if not question.strip():
        return ResearchResult(question, Status.ABSTAINED)
    passages = await deps.retriever.search(question, k=deps.settings.top_k)
    if not passages:
        return ResearchResult(question, Status.ABSTAINED)
    short, claims = await write_claims(question, passages, deps)
    return ResearchResult(
        question,
        Status.ANSWERED if claims else Status.ABSTAINED,
        answer=short,
        short_answer=short,
        claims=claims,
        passages=list(passages),
    )
