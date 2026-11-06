"""Judge: label the claims of a result with the judge model."""

from __future__ import annotations

from backend.agent.steps import verify_claims
from backend.deps import Deps
from backend.models import ClaimLabel, ResearchResult, Status


async def judge_result(result: ResearchResult, judge: Deps) -> list[ClaimLabel]:
    """Label each claim against the result's own passages.

    Use the judge model for all systems. Only ANSWERED results with claims
    are judged. For all other results, return an empty list.
    LLMFormatError propagates.
    """
    if result.status is not Status.ANSWERED or not result.claims:
        return []
    by_id = {p.id: p for p in result.passages}
    labeled = await verify_claims(
        result.claims, by_id, judge, model=judge.settings.judge_model
    )
    return [c.label for c in labeled if c.label is not None]
