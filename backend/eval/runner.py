"""Run systems over many examples. Stop cleanly when the budget or provider ends."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Sequence
from dataclasses import dataclass, replace

from backend.deps import Deps
from backend.eval.datasets import Example
from backend.eval.store import ResultStore
from backend.llm.budget import BudgetExceeded
from backend.llm.counting import CountingLLM
from backend.llm.retry import ProviderConfigError, RetryableError
from backend.models import ResearchResult, Status
from backend.systems import SYSTEMS

# These errors stop the run. The example is not stored, so a re-run does it.
STOP_ERRORS: tuple[type[Exception], ...] = (
    BudgetExceeded,
    RetryableError,
    ProviderConfigError,
)
# On this provider stop for the same question, store ERROR and continue.
MAX_PROVIDER_STOPS = 3
PROVIDER_STOPS_FILE = "provider_stops.json"


def _count_provider_stop(store: ResultStore, system: str, example_id: str) -> int:
    """Add 1 to the provider stops of this question. Return the new count."""
    path = store.run_dir / PROVIDER_STOPS_FILE
    try:
        counts = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        counts = {}
    key = f"{system}/{example_id}"
    counts[key] = int(counts.get(key, 0)) + 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(counts, indent=2), encoding="utf-8")
    return counts[key]


def stop_reason(e: BaseException) -> str:
    """Return the stop reason of a stop error.

    "budget" for BudgetExceeded, "config" for ProviderConfigError, and
    "provider" for RetryableError.
    """
    if isinstance(e, BudgetExceeded):
        return "budget"
    if isinstance(e, ProviderConfigError):
        return "config"
    return "provider"


@dataclass(frozen=True)
class RunOutcome:
    done: int
    skipped: int
    errors: int
    stopped: bool
    reason: str = ""  # "budget", "provider", "config", or "" when not stopped


async def run_example(system: str, example: Example, deps_base: Deps) -> ResearchResult:
    """Run one system on one example. All systems get the same wrapping.

    The LLM is wrapped in a new CountingLLM. `llm_calls` counts logical calls
    (cache hits included) and `llm_cache_hits` counts the cache hits.
    BudgetExceeded, RetryableError (a provider failure after all retries) and
    ProviderConfigError (a bad key, URL or model) propagate. Any other exception becomes a result with Status.ERROR.
    """
    fn = SYSTEMS[system]
    counting = CountingLLM(deps_base.llm)
    deps = replace(deps_base, llm=counting)
    start = time.monotonic()
    try:
        result = await fn(example.question, deps)
    except STOP_ERRORS:
        raise
    except Exception as e:  # noqa: BLE001 - every other failure is a result
        result = ResearchResult(
            example.question, Status.ERROR, error=f"{type(e).__name__}: {e}"
        )
    result.llm_calls = counting.calls
    result.llm_cache_hits = counting.cache_hits
    result.llm_latency_s = counting.latency_s
    result.wall_s = time.monotonic() - start
    return result


async def _run_batch(
    system: str,
    examples: Sequence[Example],
    deps_base: Deps,
    store: ResultStore,
    sem: asyncio.Semaphore,
    stop: asyncio.Event,
    reasons: list[str],
    finished: set[str],
) -> tuple[int, int, int]:
    """Run the examples whose ids are not in `finished`.

    Return (done, skipped, errors).
    """
    todo = [ex for ex in examples if ex.id not in finished]
    counts = {"done": 0, "errors": 0}

    async def one(ex: Example) -> None:
        async with sem:
            if stop.is_set():
                return
            try:
                result = await run_example(system, ex, deps_base)
            except STOP_ERRORS as e:
                stops = 0
                if isinstance(e, RetryableError):
                    stops = _count_provider_stop(store, system, ex.id)
                if stops < MAX_PROVIDER_STOPS:
                    if not stop.is_set():
                        reasons.append(stop_reason(e))
                    stop.set()
                    return
                # The provider fails on this question every time. Store an
                # error, so that the run can continue past it.
                result = ResearchResult(
                    ex.question,
                    Status.ERROR,
                    error=f"provider failed {MAX_PROVIDER_STOPS} times",
                )
            store.append(system, ex.id, result)
            counts["done"] += 1
            if result.status is Status.ERROR:
                counts["errors"] += 1

    await asyncio.gather(*(one(ex) for ex in todo))
    return counts["done"], len(examples) - len(todo), counts["errors"]


async def run_system(
    system: str,
    examples: Sequence[Example],
    deps_base: Deps,
    store: ResultStore,
    *,
    concurrency: int = 4,
) -> RunOutcome:
    """Run `system` on the examples that are not in the store.

    On a stop error (see STOP_ERRORS), start no new examples. Examples
    that are running finish and are stored. The example that raised is not
    stored, so a re-run does it again. On the third provider stop for the
    same question, that question is stored as ERROR and the run continues.
    """
    sem = asyncio.Semaphore(max(concurrency, 1))
    stop = asyncio.Event()
    reasons: list[str] = []
    done, skipped, errors = await _run_batch(
        system, examples, deps_base, store, sem, stop, reasons, store.done_ids(system)
    )
    return RunOutcome(
        done, skipped, errors, stop.is_set(), reasons[0] if reasons else ""
    )


async def run_systems(
    systems: Sequence[str],
    examples: Sequence[Example],
    deps_base: Deps,
    store: ResultStore,
    *,
    concurrency: int = 4,
) -> dict[str, RunOutcome]:
    """Run all systems, interleaved, so that a stop leaves them with the same ids.

    The examples are split into chunks of `concurrency`. Every system runs on
    a chunk before the next chunk starts. After a stop, no new chunk and no
    new system starts. Then every outcome has `stopped=True` and the reason.
    """
    systems = list(dict.fromkeys(systems))  # run each system one time
    size = max(concurrency, 1)
    sem = asyncio.Semaphore(size)
    stop = asyncio.Event()
    reasons: list[str] = []
    totals = {s: [0, 0, 0] for s in systems}
    # Read the store one time. New results do not change which ids are skipped.
    finished = {s: store.done_ids(s) for s in systems}
    for i in range(0, len(examples), size):
        chunk = examples[i : i + size]
        for system in systems:
            if stop.is_set():
                break
            got = await _run_batch(
                system, chunk, deps_base, store, sem, stop, reasons, finished[system]
            )
            totals[system] = [a + b for a, b in zip(totals[system], got)]
        if stop.is_set():
            break
    reason = reasons[0] if reasons else ""
    return {
        s: RunOutcome(t[0], t[1], t[2], stop.is_set(), reason)
        for s, t in totals.items()
    }
