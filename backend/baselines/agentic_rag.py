"""Agentic RAG baseline: search, grade, optionally re-query, then write."""

from __future__ import annotations

from backend.agent.evidence import EvidenceStore
from backend.agent.prompts import grade_messages
from backend.agent.steps import write_claims
from backend.deps import Deps
from backend.llm.jsonutil import complete_json
from backend.models import ResearchResult, Status


async def agentic_rag(
    question: str, deps: Deps, max_rounds: int | None = None
) -> ResearchResult:
    if not question.strip():
        return ResearchResult(question, Status.ABSTAINED)
    rounds = deps.settings.agentic_max_rounds if max_rounds is None else max_rounds
    store = EvidenceStore()
    query = question
    seen = {question.strip().lower()}
    trace: list[dict] = []
    for _ in range(max(rounds, 0)):
        found = await deps.retriever.search(query, k=deps.settings.top_k)
        if not found:
            trace.append({"node": "search", "query": query, "retrieved": 0})
            break
        obj = await complete_json(
            deps.llm,
            grade_messages(question, found),
            model=deps.settings.agent_model,
            required_keys={"relevant_ids", "sufficient"},
        )
        raw = obj["relevant_ids"] if isinstance(obj["relevant_ids"], list) else []
        relevant = {str(i) for i in raw}
        store.add(p for p in found if p.id in relevant)
        sufficient = obj["sufficient"] is True
        trace.append(
            {
                "node": "search",
                "query": query,
                "retrieved": len(found),
                "sufficient": sufficient,
            }
        )
        query = str(obj.get("next_query", "")).strip()
        if sufficient or not query or query.lower() in seen:
            break
        seen.add(query.lower())
    passages = store.all()
    if not passages:
        return ResearchResult(question, Status.ABSTAINED, trace=trace)
    short, claims = await write_claims(question, passages, deps)
    return ResearchResult(
        question,
        Status.ANSWERED if claims else Status.ABSTAINED,
        answer=short,
        short_answer=short,
        claims=claims,
        passages=passages,
        trace=trace,
    )
