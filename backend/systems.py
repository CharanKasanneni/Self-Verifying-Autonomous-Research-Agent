"""Registry of the systems that the evaluation compares."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any

from backend.agent.runner import run_agent
from backend.baselines.agentic_rag import agentic_rag
from backend.baselines.single_pass import single_pass
from backend.deps import Deps
from backend.models import ResearchResult

SystemFn = Callable[[str, Deps], Awaitable[ResearchResult]]


def _with_settings(deps: Deps, **changes: Any) -> Deps:
    """Return a copy of deps with changed settings. Do not change `deps`."""
    return replace(deps, settings=replace(deps.settings, **changes))


async def _agent(question: str, deps: Deps) -> ResearchResult:
    # Look up run_agent at call time, so that tests can replace it.
    return await run_agent(question, deps)


async def _single_pass(question: str, deps: Deps) -> ResearchResult:
    return await single_pass(question, deps)


async def _agentic_rag(question: str, deps: Deps) -> ResearchResult:
    return await agentic_rag(question, deps)


async def _agent_no_verify(question: str, deps: Deps) -> ResearchResult:
    return await run_agent(question, _with_settings(deps, enable_verify=False))


async def _agent_no_gaps(question: str, deps: Deps) -> ResearchResult:
    return await run_agent(question, _with_settings(deps, max_gap_rounds=0))


async def _agent_serial(question: str, deps: Deps) -> ResearchResult:
    return await run_agent(question, _with_settings(deps, parallel_research=False))


SYSTEMS: dict[str, SystemFn] = {
    "agent": _agent,
    "single_pass": _single_pass,
    "agentic_rag": _agentic_rag,
    "agent_no_verify": _agent_no_verify,
    "agent_no_gaps": _agent_no_gaps,
    "agent_serial": _agent_serial,
}
