"""Agent steps."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace

from backend.agent.prompts import (
    contradictions_messages,
    gaps_messages,
    plan_messages,
    verify_messages,
    write_messages,
)
from backend.deps import Deps
from backend.llm.jsonutil import LLMFormatError, complete_json
from backend.models import Claim, ClaimLabel, Contradiction, Passage


def clean_queries(raw: object, cap: int) -> list[str]:
    """Strip, drop blanks, dedupe (case-insensitive, first wins), cap at `cap`."""
    if not isinstance(raw, list):
        raise LLMFormatError("queries must be a list")
    out: list[str] = []
    seen: set[str] = set()
    for q in raw:
        if not isinstance(q, str):
            continue
        s = q.strip()
        key = s.casefold()
        if not s or key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out[: max(cap, 0)]


async def plan_queries(question: str, deps: Deps) -> list[str]:
    """Split the question into at most `max_subqueries` search queries."""
    obj = await complete_json(
        deps.llm,
        plan_messages(question),
        model=deps.settings.agent_model,
        required_keys={"queries"},
    )
    queries = clean_queries(obj["queries"], deps.settings.max_subqueries)
    # PLAN_GAP: the brief does not say what to do when the planner returns no
    # usable queries. Implemented as: search the question itself.
    return queries or [question.strip()]


async def check_gaps(
    question: str, passages: Sequence[Passage], deps: Deps
) -> tuple[bool, list[str]]:
    """Return (sufficient, new_queries); new queries are capped like plan."""
    obj = await complete_json(
        deps.llm,
        gaps_messages(question, passages),
        model=deps.settings.agent_model,
        required_keys={"sufficient", "new_queries"},
    )
    if not isinstance(obj["sufficient"], bool):
        raise LLMFormatError("'sufficient' must be a boolean")
    return obj["sufficient"], clean_queries(
        obj["new_queries"], deps.settings.max_subqueries
    )


async def research_worker(query: str, deps: Deps) -> list[Passage]:
    """Run one search; the caller adds the passages to the shared store."""
    return await deps.retriever.search(query, k=deps.settings.top_k)


async def write_claims(
    question: str, passages: Sequence[Passage], deps: Deps
) -> tuple[str, list[Claim]]:
    """Return (short_answer, claims); empty claims means not enough evidence."""
    obj = await complete_json(
        deps.llm,
        write_messages(question, passages),
        model=deps.settings.agent_model,
        required_keys={"short_answer", "claims"},
    )
    if not isinstance(obj["claims"], list):
        raise LLMFormatError("'claims' must be a list")
    allowed = {p.id for p in passages}
    claims = []
    for c in obj["claims"]:
        if not isinstance(c, dict) or "text" not in c:
            continue
        raw_ids = c.get("passage_ids", [])
        ids = [str(i) for i in raw_ids] if isinstance(raw_ids, list) else []
        claims.append(Claim(str(c["text"]), [i for i in ids if i in allowed]))
    return str(obj["short_answer"]), claims


async def verify_claims(
    claims: Sequence[Claim],
    passages_by_id: Mapping[str, Passage],
    deps: Deps,
    *,
    model: str,
) -> list[Claim]:
    """Label each claim in one batched call; uncheckable claims are NOT_SUPPORTED."""
    out = [replace(c) for c in claims]
    to_check: list[tuple[int, str, list[Passage]]] = []
    for i, c in enumerate(claims):
        if c.passage_ids and all(pid in passages_by_id for pid in c.passage_ids):
            to_check.append((i, c.text, [passages_by_id[p] for p in c.passage_ids]))
        else:
            out[i].label = ClaimLabel.NOT_SUPPORTED
            out[i].rationale = "No valid cited passage."
    if not to_check:
        return out
    obj = await complete_json(
        deps.llm, verify_messages(to_check), model=model, required_keys={"results"}
    )
    results = obj["results"]
    if not isinstance(results, list):
        raise LLMFormatError("'results' must be a list")
    by_index: dict[int, dict] = {}
    for r in results:
        if isinstance(r, dict) and isinstance(r.get("index"), int):
            by_index[r["index"]] = r
    for i, _, _ in to_check:
        r = by_index.get(i)
        if r is None:
            raise LLMFormatError(f"verifier result missing for claim index {i}")
        try:
            out[i].label = ClaimLabel(r.get("label"))
        except ValueError:
            raise LLMFormatError(f"invalid claim label {r.get('label')!r}") from None
        out[i].rationale = str(r.get("rationale", ""))
    return out


async def find_contradictions(
    passages: Sequence[Passage], deps: Deps, *, model: str
) -> list[Contradiction]:
    """Ask the model for contradictory passage pairs; unknown ids are dropped."""
    passages = list(passages)[: deps.settings.max_contradiction_passages]
    if len(passages) < 2:
        return []
    obj = await complete_json(
        deps.llm,
        contradictions_messages(passages),
        model=model,
        required_keys={"contradictions"},
    )
    ids = {p.id for p in passages}
    found: list[Contradiction] = []
    for x in obj["contradictions"] if isinstance(obj["contradictions"], list) else []:
        if not isinstance(x, dict):
            continue
        a, b = str(x.get("a", "")), str(x.get("b", ""))
        if a in ids and b in ids and a != b:
            found.append(Contradiction(a, b, str(x.get("description", ""))))
    return found
