"""Entry point: run the research agent graph for one question."""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator
from dataclasses import dataclass

from backend.agent.graph import build_graph
from backend.agent.state import initial_state
from backend.deps import Deps
from backend.models import Claim, Passage, ResearchResult, Status

RECURSION_LIMIT = 100


@dataclass(frozen=True)
class AgentEvent:
    """The agent state after one graph step.

    `result` is None until the `finalize` step.
    """

    step: str
    claims: list[Claim]
    passages: list[Passage]
    result: ResearchResult | None


async def stream_agent(question: str, deps: Deps) -> AsyncIterator[AgentEvent]:
    """Run the agent and give one event after each graph step.

    The last event has step "finalize" and a result. An empty question gives
    one abstained "finalize" event and no LLM call. LLMFormatError propagates.
    """
    if not question.strip():
        result = ResearchResult(question=question, status=Status.ABSTAINED)
        yield AgentEvent("finalize", [], [], result)
        return
    graph = build_graph(deps)
    step: str | None = None
    stream = graph.astream(
        initial_state(question),
        config={"recursion_limit": RECURSION_LIMIT},
        stream_mode=["updates", "values"],
    )
    # Close the graph stream when this generator closes (for example, a cancel).
    async with contextlib.aclosing(stream) as chunks:
        async for mode, chunk in chunks:
            if mode == "updates":
                # The graph has no parallel nodes, so each chunk has one node.
                step = next(iter(chunk))
            elif mode == "values" and step is not None:
                # The first "values" chunk is the initial state. It has no step.
                yield AgentEvent(
                    step, list(chunk["claims"]), chunk["store"].all(), chunk["result"]
                )
                step = None


async def run_agent(question: str, deps: Deps) -> ResearchResult:
    """Run the agent. LLMFormatError propagates (the runner maps it to ERROR).

    `llm_calls` is left at 0; the experiment runner fills it from a CountingLLM.
    """
    if not question.strip():
        return ResearchResult(question=question, status=Status.ABSTAINED)
    graph = build_graph(deps)
    s = await graph.ainvoke(
        initial_state(question), config={"recursion_limit": RECURSION_LIMIT}
    )
    result = s["result"]
    if result is None:  # pragma: no cover - every path ends in finalize
        raise RuntimeError("agent graph ended without a result")
    return result
