"""LangGraph research agent.

Flow: plan -> research -> gaps -> (research | write) -> verify ->
(research | finalize) -> END. After a verify-triggered research run the graph
goes straight back to write (no gap check). With enable_verify=False:
write -> finalize, with no verify or contradiction calls.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Sequence
from typing import Any, Literal

from langgraph.graph import END, StateGraph

from backend.agent.evidence import EvidenceStore
from backend.agent.state import AgentState
from backend.agent.steps import (
    check_gaps,
    clean_queries,
    find_contradictions,
    plan_queries,
    research_worker,
    verify_claims,
    write_claims,
)
from backend.config import Settings
from backend.deps import Deps
from backend.models import (
    Claim,
    ClaimLabel,
    Contradiction,
    Passage,
    ResearchResult,
    Status,
)

ABSTAIN_ANSWER = "Insufficient evidence."


def route_after_verify(
    claims: Sequence[Claim], verify_loop: int, settings: Settings
) -> Literal["research", "finalize"]:
    """Research again if any claim is not SUPPORTED and loops remain."""
    if verify_loop < settings.max_verify_loops and any(
        c.label is not ClaimLabel.SUPPORTED for c in claims
    ):
        return "research"
    return "finalize"


def format_answer(claims: Sequence[Claim]) -> str:
    """Each claim followed by its citations as `[id,id]`, one per line."""
    return "\n".join(
        f"{c.text} [{','.join(c.passage_ids)}]" if c.passage_ids else c.text
        for c in claims
    )


def finalize_result(
    question: str,
    short_answer: str,
    claims: Sequence[Claim],
    contradictions: Sequence[Contradiction],
    store: EvidenceStore,
    settings: Settings,
) -> ResearchResult:
    """Keep SUPPORTED claims; abstain when there are too few or too small a share."""
    # PLAN_GAP: with enable_verify=False claims carry label=None, and the brief
    # says to keep all of them. Implemented as: keep every claim (share = 1).
    if settings.enable_verify:
        kept = [c for c in claims if c.label is ClaimLabel.SUPPORTED]
    else:
        kept = list(claims)
    base = ResearchResult(
        question=question,
        status=Status.ABSTAINED,
        answer=ABSTAIN_ANSWER,
        passages=store.all(),
        contradictions=list(contradictions),
    )
    if (
        not claims
        or len(kept) < settings.min_supported_claims
        or len(kept) / len(claims) < settings.min_supported_ratio
    ):
        return base
    base.status = Status.ANSWERED
    base.answer = format_answer(kept)
    base.short_answer = short_answer
    base.claims = kept
    return base


def _dedupe_cap(candidates: Iterable[Passage | None], cap: int) -> list[Passage]:
    out: list[Passage] = []
    seen: set[str] = set()
    for p in candidates:
        if len(out) >= cap:
            break
        if p is not None and p.id not in seen:
            seen.add(p.id)
            out.append(p)
    return out


def writer_evidence(
    claims: Sequence[Claim], store: EvidenceStore, last_added: int, cap: int
) -> list[Passage]:
    """Deduped, capped at `cap`, in order: passages cited by SUPPORTED claims
    (claim order), passages added by the latest research run, rest of store."""
    all_p = store.all()
    newest = all_p[len(all_p) - last_added :] if last_added > 0 else []
    supported = (
        store.get(pid)
        for c in claims
        if c.label is ClaimLabel.SUPPORTED
        for pid in c.passage_ids
    )
    return _dedupe_cap([*supported, *newest, *all_p], cap)


def contradiction_passages(
    claims: Sequence[Claim], store: EvidenceStore, cap: int
) -> list[Passage]:
    """Passages cited by `claims` first (claim order, deduped), then the store."""
    cited = (store.get(pid) for c in claims for pid in c.passage_ids)
    return _dedupe_cap([*cited, *store.all()], cap)


def _trace(s: AgentState, node: str) -> list[dict]:
    return [*s["trace"], {"node": node}]


def build_graph(deps: Deps) -> Any:
    """Compile the agent graph; nodes are closures over `deps`."""
    settings = deps.settings

    async def plan(s: AgentState) -> dict:
        queries = await plan_queries(s["question"], deps)
        return {"subqueries": queries, "trace": _trace(s, "plan")}

    async def research(s: AgentState) -> dict:
        queries = list(s["subqueries"])
        if settings.parallel_research:
            results = await asyncio.gather(*(research_worker(q, deps) for q in queries))
        else:
            results = [await research_worker(q, deps) for q in queries]
        # Added in query order so the store is deterministic under gather.
        added = sum(s["store"].add(passages) for passages in results)
        return {
            "subqueries": [],
            "last_added": added,
            "trace": _trace(s, "research"),
        }

    def evidence(s: AgentState) -> list[Passage]:
        """Writer / gap-check input, capped at max_write_passages."""
        return writer_evidence(
            s["claims"], s["store"], s["last_added"], settings.max_write_passages
        )

    async def gaps(s: AgentState) -> dict:
        sufficient, new = await check_gaps(s["question"], evidence(s), deps)
        update: dict = {"subqueries": [], "trace": _trace(s, "gaps")}
        # PLAN_GAP: "insufficient" with no new queries has nothing to search.
        # Implemented as: go on to write.
        if not sufficient and new and s["gap_round"] < settings.max_gap_rounds:
            update["subqueries"] = new
            update["gap_round"] = s["gap_round"] + 1
        return update

    async def write(s: AgentState) -> dict:
        update: dict = {"trace": _trace(s, "write")}
        passages = evidence(s)
        if not passages:
            update.update(short_answer="", claims=[], status=Status.ABSTAINED)
            return update
        short, claims = await write_claims(s["question"], passages, deps)
        update.update(
            short_answer=short,
            claims=claims,
            status=Status.ANSWERED if claims else Status.ABSTAINED,
        )
        return update

    async def verify(s: AgentState) -> dict:
        by_id = {p.id: p for p in s["store"].all()}
        # The brief says "Verify uses agent_model".
        labelled = await verify_claims(
            s["claims"], by_id, deps, model=settings.agent_model
        )
        update: dict = {
            "claims": labelled,
            "subqueries": [],
            "trace": _trace(s, "verify"),
        }
        if route_after_verify(labelled, s["verify_loop"], settings) == "research":
            unsupported = [
                c.text for c in labelled if c.label is not ClaimLabel.SUPPORTED
            ]
            # PLAN_GAP: unsupported claim texts may all be blank after cleaning.
            # Implemented as: search the question instead, so the route holds.
            queries = clean_queries(unsupported, settings.max_subqueries)
            update["subqueries"] = queries or [s["question"].strip()]
            update["verify_loop"] = s["verify_loop"] + 1
        return update

    async def finalize(s: AgentState) -> dict:
        trace = _trace(s, "finalize")
        result = finalize_result(
            s["question"],
            s["short_answer"],
            s["claims"],
            [],
            s["store"],
            settings,
        )
        contradictions: list[Contradiction] = []
        # Only answered results get the contradiction check (no call when
        # abstaining); verify disabled means no contradiction check at all.
        if settings.enable_verify and result.status is Status.ANSWERED:
            contradictions = await find_contradictions(
                contradiction_passages(
                    s["claims"], s["store"], settings.max_contradiction_passages
                ),
                deps,
                model=settings.agent_model,
            )
            result.contradictions = list(contradictions)
        result.trace = list(trace)
        return {
            "contradictions": contradictions,
            "status": result.status,
            "result": result,
            "trace": trace,
        }

    def after_research(s: AgentState) -> Literal["gaps", "write", "finalize"]:
        if s["verify_loop"] == 0:
            return "gaps"
        # Verify-triggered research that found nothing new: rewriting would
        # see the same evidence, so finalize with the current labels.
        return "write" if s["last_added"] > 0 else "finalize"

    def after_gaps(s: AgentState) -> Literal["research", "write"]:
        return "research" if s["subqueries"] else "write"

    def after_write(s: AgentState) -> Literal["verify", "finalize"]:
        return "verify" if settings.enable_verify and s["claims"] else "finalize"

    def after_verify(s: AgentState) -> Literal["research", "finalize"]:
        # The verify node set subqueries only when route_after_verify said so.
        return "research" if s["subqueries"] else "finalize"

    g = StateGraph(AgentState)
    g.add_node("plan", plan)
    g.add_node("research", research)
    g.add_node("gaps", gaps)
    g.add_node("write", write)
    g.add_node("verify", verify)
    g.add_node("finalize", finalize)
    g.set_entry_point("plan")
    g.add_edge("plan", "research")
    g.add_conditional_edges(
        "research",
        after_research,
        {"gaps": "gaps", "write": "write", "finalize": "finalize"},
    )
    g.add_conditional_edges(
        "gaps", after_gaps, {"research": "research", "write": "write"}
    )
    g.add_conditional_edges(
        "write", after_write, {"verify": "verify", "finalize": "finalize"}
    )
    g.add_conditional_edges(
        "verify", after_verify, {"research": "research", "finalize": "finalize"}
    )
    g.add_edge("finalize", END)
    return g.compile()
