"""Answer one live question with web search, a depth, and a time limit.

The CLI and the MCP server call `ask`. Depth only changes agent settings.
At the time limit, `ask` stops the run and keeps the claims that the verifier
already labeled supported.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace

from backend.agent.graph import ABSTAIN_ANSWER, format_answer
from backend.agent.runner import AgentEvent, stream_agent
from backend.config import Settings, load_settings
from backend.deps import Deps
from backend.fetch.fetcher import PageFetcher
from backend.llm.budget import BudgetExceeded
from backend.llm.counting import CountingLLM
from backend.llm.factory import build_llm
from backend.llm.jsonutil import LLMFormatError
from backend.llm.retry import ProviderConfigError, RetryableError
from backend.models import Claim, ClaimLabel, Passage, ResearchResult, Status
from backend.retrieval.chain import build_retriever

DEPTHS: dict[str, dict[str, int]] = {
    "quick": {"max_subqueries": 2, "max_gap_rounds": 0, "top_k": 5},
    "standard": {"max_subqueries": 3, "max_gap_rounds": 2, "top_k": 5},
    "deep": {"max_subqueries": 4, "max_gap_rounds": 2, "top_k": 8},
}

QUOTA_MESSAGE = "LLM quota used up. Try again later."
PROVIDER_MESSAGE = "The LLM provider failed after all retries. Try again later."
CONFIG_MESSAGE = (
    "The LLM provider refused the request. "
    "Make sure that the API key, the base URL, and the model name in .env "
    "are correct."
)
BAD_FORMAT_MESSAGE = "The LLM gave a reply in a bad format. Try again."
TIME_LIMIT_REASON = "time limit"
BAD_REPLY_REASON = "bad LLM reply"


class LiveStop(Exception):
    """The LLM quota is used up, or the provider failed after all retries.

    The message holds no key text and no provider text.
    """


class LiveConfigError(Exception):
    """The provider refused the key, the base URL, or the model.

    The message holds no key text and no provider text.
    """


@dataclass
class LiveAnswer:
    result: ResearchResult
    # One entry for each search call: the provider that answered, or "none".
    providers_used: list[str]
    # "time limit" or "bad LLM reply" when the run stopped early.
    # Empty otherwise.
    reason: str = ""


def build_live_deps(settings: Settings) -> Deps:
    """Make the LLM stack and a new search chain for one live run."""
    # The fetcher uses the plain user agent. The contact goes only to Wikipedia.
    fetcher = PageFetcher(settings.cache_dir.parent / "pages")
    return Deps(build_llm(settings), build_retriever(settings, fetcher), settings)


def _cited(
    claims_passage_ids: list[list[str]], passages: list[Passage]
) -> list[Passage]:
    """Passages that the claims cite, in claim order, with no duplicates."""
    by_id = {p.id: p for p in passages}
    out: list[Passage] = []
    seen: set[str] = set()
    for ids in claims_passage_ids:
        for pid in ids:
            if pid in by_id and pid not in seen:
                seen.add(pid)
                out.append(by_id[pid])
    return out


def _partial(
    question: str, verified: list[Claim], passages: list[Passage]
) -> ResearchResult:
    """The result at the time limit: only the claims labeled supported.

    `verified` holds the claims of the latest verify step. `passages` holds
    the passages of the last event (the store only grows).
    """
    supported = [c for c in verified if c.label is ClaimLabel.SUPPORTED]
    if not supported:
        return ResearchResult(question, Status.ABSTAINED, answer=ABSTAIN_ANSWER)
    return ResearchResult(
        question,
        Status.PARTIAL,
        answer=format_answer(supported),
        claims=supported,
        passages=_cited([c.passage_ids for c in supported], passages),
    )


async def ask(
    question: str,
    depth: str = "standard",
    *,
    deps: Deps | None = None,
    time_limit_s: float | None = None,
    on_event: Callable[[AgentEvent], Awaitable[None]] | None = None,
) -> LiveAnswer:
    """Research one question and return the result and the provider trace.

    At the time limit, or after a reply in a bad format, the run stops. The
    answer then holds the claims that the verifier labeled supported (status
    partial), or no claims (status abstained at the time limit, status error
    after a bad reply). `reason` tells why the run stopped.

    Raises ValueError for a bad depth, LiveStop for a quota or provider stop,
    and LiveConfigError for a refused key, base URL, or model.
    """
    if depth not in DEPTHS:
        raise ValueError("depth must be quick, standard or deep")
    if deps is None:
        deps = build_live_deps(load_settings())
    if time_limit_s is None:
        time_limit_s = deps.settings.live_time_limit_s
    counter = CountingLLM(deps.llm)
    run_deps = Deps(counter, deps.retriever, replace(deps.settings, **DEPTHS[depth]))
    # Provider trace length before this run: a reused retriever keeps old
    # entries, and this answer must show only the entries of this run.
    used_before = len(getattr(deps.retriever, "used", []))
    last: AgentEvent | None = None
    # Claims of the latest verify step. A later write step makes new claims
    # with no labels, so the last event can lose the supported claims.
    verified: list[Claim] = []
    reason = ""
    limit = asyncio.timeout(time_limit_s)
    try:
        # The timeout cancels the awaited LLM or search call at the limit.
        async with (
            limit,
            contextlib.aclosing(stream_agent(question, run_deps)) as events,
        ):
            async for event in events:
                last = event
                if event.step == "verify":
                    verified = event.claims
                if on_event is not None:
                    # An error in the callback must not stop the run.
                    with contextlib.suppress(Exception):
                        await on_event(event)
    except TimeoutError:
        # A TimeoutError from a call (not from the limit) is not a stop.
        if not limit.expired():
            raise
        reason = TIME_LIMIT_REASON
    except LLMFormatError:
        reason = BAD_REPLY_REASON
    except BudgetExceeded:
        raise LiveStop(QUOTA_MESSAGE) from None
    except RetryableError:
        raise LiveStop(PROVIDER_MESSAGE) from None
    except ProviderConfigError:
        raise LiveConfigError(CONFIG_MESSAGE) from None
    if last is not None and last.result is not None:
        # The run ended at the limit after finalize: the result is complete.
        result, reason = last.result, ""
    elif reason:
        result = _partial(question, verified, last.passages if last else [])
        if reason == BAD_REPLY_REASON and result.status is Status.ABSTAINED:
            # Nothing is verified, so "abstained" would be wrong: the run failed.
            result = ResearchResult(question, Status.ERROR, error=BAD_FORMAT_MESSAGE)
    else:  # pragma: no cover - every run ends in finalize
        raise RuntimeError("agent run ended without a result")
    result.llm_calls = counter.calls
    result.llm_cache_hits = counter.cache_hits
    result.llm_latency_s = counter.latency_s
    providers = list(getattr(deps.retriever, "used", []))[used_before:]
    return LiveAnswer(result, providers, reason)


def answer_to_dict(a: LiveAnswer) -> dict:
    """The JSON shape of the CLI `--json` output and the MCP `research` tool."""
    r = a.result
    providers: list[str] = []
    for name in a.providers_used:
        if name != "none" and name not in providers:
            providers.append(name)
    # The sources hold the cited passages. They also hold the passages that the
    # contradictions name, so the user can look up each id in the output.
    ids = [c.passage_ids for c in r.claims]
    ids.append([i for x in r.contradictions for i in (x.passage_a, x.passage_b)])
    sources = _cited(ids, r.passages)
    d: dict = {
        "status": r.status.value,
        "answer": r.answer,
        "claims": [
            {
                "text": c.text,
                "label": c.label.value if c.label is not None else None,
                "sources": list(c.passage_ids),
            }
            for c in r.claims
        ],
        "sources": [
            {"id": p.id, "title": p.title, "url": p.source, "text": p.text}
            for p in sources
        ],
        "contradictions": [
            {"a": x.passage_a, "b": x.passage_b, "description": x.description}
            for x in r.contradictions
        ],
        "provider_used": providers,
        "llm_calls": r.llm_calls,
    }
    if a.reason:
        d["reason"] = a.reason
    return d
