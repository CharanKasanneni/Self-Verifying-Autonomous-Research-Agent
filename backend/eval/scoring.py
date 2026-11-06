"""Score a run: answer quality, abstention, hallucination, contradictions, cost."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from backend.agent.steps import verify_claims
from backend.deps import Deps
from backend.eval.datasets import FEVER_LABELS, DatasetBundle, Example
from backend.eval.judge import judge_result
from backend.eval.metrics import (
    bootstrap_ci,
    classification_report,
    cohens_kappa,
    exact_match,
    f1,
    hallucination_rate,
    paired_bootstrap_diff,
)
from backend.eval.store import ResultStore
from backend.llm.jsonutil import LLMFormatError
from backend.llm.retry import ProviderConfigError
from backend.models import Claim, ClaimLabel, ResearchResult, Status

# Verifier label -> FEVER label.
FEVER_MAP: dict[ClaimLabel, str] = {
    ClaimLabel.SUPPORTED: "SUPPORTS",
    ClaimLabel.CONTRADICTED: "REFUTES",
    ClaimLabel.NOT_SUPPORTED: "NOT ENOUGH INFO",
}
# A verifier call that fails gets this label. It never equals a gold label.
VERIFIER_ERROR = "ERROR"

# Per-question metrics that get a paired diff of `agent` against each system.
PAIRED_METRICS = (
    "exact_match",
    "f1",
    "hallucination",
    "correct_abstain",
    "wrong_abstain",
    "contradiction_recall",
)
# Metrics of the main tables. They are also computed over the common ids.
MAIN_METRICS = (
    "exact_match",
    "f1",
    "correct_abstain",
    "wrong_abstain",
    "hallucination",
    "contradiction_recall",
    "contradiction_fp",
)
COST_METRICS = ("llm_calls", "cache_hit_share", "wall_s", "llm_latency_s")
# Number of judge calls that run at the same time.
JUDGE_CONCURRENCY = 4


def hypothesis_verdict(
    diff_ci: tuple[float, float, float], *, lower_is_better: bool
) -> str:
    """Return the verdict for a (mean, low, high) difference of agent - other.

    "supported": the interval excludes 0 in the favorable direction.
    "not supported": it excludes 0 in the unfavorable direction.
    "inconclusive": the interval includes 0.
    """
    _, low, high = diff_ci
    if high < 0:
        return "supported" if lower_is_better else "not supported"
    if low > 0:
        return "not supported" if lower_is_better else "supported"
    return "inconclusive"


def _stat(values: Sequence[float], seed: int) -> dict[str, float] | None:
    """Mean and 95% bootstrap interval. None if there are no values."""
    if not values:
        return None
    mean, low, high = bootstrap_ci(list(values), seed=seed)
    return {"mean": mean, "low": low, "high": high, "n": len(values)}


def _paired(
    a: Mapping[str, float], b: Mapping[str, float], seed: int
) -> dict[str, float] | None:
    """Paired difference a - b over the ids that both have. None if none."""
    ids = sorted(set(a) & set(b))
    if not ids:
        return None
    mean, low, high = paired_bootstrap_diff(
        [a[i] for i in ids], [b[i] for i in ids], seed=seed
    )
    return {"mean": mean, "low": low, "high": high, "n": len(ids)}


def _prediction(result: ResearchResult) -> str:
    """The short answer counts only when the status is ANSWERED."""
    return result.short_answer if result.status is Status.ANSWERED else ""


def _contradiction_record(ex: Example, result: ResearchResult) -> tuple[bool, bool]:
    """Return (flagged_expected_pair, flagged_any) for one result."""
    flagged_any = bool(result.contradictions)
    if ex.injected_pair is None:
        return False, flagged_any
    pair = set(ex.injected_pair)
    expected = any({c.passage_a, c.passage_b} == pair for c in result.contradictions)
    return expected, flagged_any


async def _judge_all(
    ids: Sequence[str], results: Mapping[str, ResearchResult], judge: Deps
) -> dict[str, list[ClaimLabel] | None]:
    """Judge the results at the same time, at most JUDGE_CONCURRENCY at once.

    The value is None when the judge reply had a bad format. BudgetExceeded
    and RetryableError propagate after all calls end (replies are cached).
    """
    sem = asyncio.Semaphore(JUDGE_CONCURRENCY)

    async def one(ex_id: str) -> list[ClaimLabel] | None:
        async with sem:
            try:
                return await judge_result(results[ex_id], judge)
            except LLMFormatError:
                return None

    out = await asyncio.gather(*(one(i) for i in ids), return_exceptions=True)
    failures = [item for item in out if isinstance(item, BaseException)]
    # A config error wins: a resume does not help until the config is fixed.
    for item in failures:
        if isinstance(item, ProviderConfigError):
            raise item
    if failures:
        raise failures[0]
    return dict(zip(ids, out, strict=True))  # type: ignore[arg-type]


def _set_worst(
    per: dict[str, dict[str, float]],
    ex: Example,
    ex_id: str,
    has_injected: bool,
    *,
    answer_metrics: bool,
) -> None:
    """Give an ERROR result the worst value on each metric that applies."""
    if ex.answerable:
        per["wrong_abstain"][ex_id] = 1.0
        if answer_metrics:
            per["exact_match"][ex_id] = 0.0
            per["f1"][ex_id] = 0.0
    else:
        per["correct_abstain"][ex_id] = 0.0
    if ex.injected_pair is not None:
        per["contradiction_recall"][ex_id] = 0.0
    elif has_injected:
        per["contradiction_fp"][ex_id] = 1.0
    per["hallucination"][ex_id] = 1.0


async def _per_question(
    examples: Mapping[str, Example],
    results: Mapping[str, ResearchResult],
    judge: Deps,
    *,
    answer_metrics: bool,
) -> tuple[dict[str, dict[str, float]], list[str], list[str]]:
    """Return per-metric {example id: value}, error ids, and judge error ids."""
    per: dict[str, dict[str, float]] = {k: {} for k in (*MAIN_METRICS, *COST_METRICS)}
    errors: list[str] = []
    judge_errors: list[str] = []
    has_injected = any(e.injected_pair is not None for e in examples.values())
    ids = sorted(i for i in results if i in examples)
    labels_by_id = await _judge_all(ids, results, judge)
    for ex_id in ids:
        ex = examples[ex_id]
        r = results[ex_id]
        if r.status is Status.ERROR:
            # A failed question never counts as good. It gets the worst value
            # on every metric. We do not read the contents of the result.
            errors.append(ex_id)
            _set_worst(per, ex, ex_id, has_injected, answer_metrics=answer_metrics)
        else:
            abstained = r.status is Status.ABSTAINED
            if ex.answerable:
                per["wrong_abstain"][ex_id] = float(abstained)
                if answer_metrics:
                    pred = _prediction(r)
                    per["exact_match"][ex_id] = exact_match(pred, ex.gold_answers)
                    per["f1"][ex_id] = f1(pred, ex.gold_answers)
            else:
                per["correct_abstain"][ex_id] = float(abstained)
            if ex.injected_pair is not None:
                expected, _ = _contradiction_record(ex, r)
                per["contradiction_recall"][ex_id] = float(expected)
            elif has_injected:
                _, flagged = _contradiction_record(ex, r)
                per["contradiction_fp"][ex_id] = float(flagged)
            labels = labels_by_id[ex_id]
            if labels is None:
                judge_errors.append(ex_id)
                labels = []
            rate = hallucination_rate(labels)
            if rate is not None:
                per["hallucination"][ex_id] = rate
        per["llm_calls"][ex_id] = float(r.llm_calls)
        if r.llm_calls:
            per["cache_hit_share"][ex_id] = r.llm_cache_hits / r.llm_calls
        # Cache hits take about 0 s, so time uses only uncached questions.
        if r.llm_cache_hits == 0:
            per["wall_s"][ex_id] = r.wall_s
            per["llm_latency_s"][ex_id] = r.llm_latency_s
    return per, errors, judge_errors


async def _verifier_block(
    bundle: DatasetBundle,
    examples: Mapping[str, Example],
    agent: Deps,
    judge: Deps,
    agent_model: str,
) -> dict[str, Any]:
    """Check the agent verifier and the judge against the FEVER gold labels.

    Only the examples of this run are used. The agent model runs on the agent
    provider, and the judge model runs on the judge provider.
    """
    sub = DatasetBundle(bundle.name, list(examples.values()), bundle.corpus)
    out: dict[str, Any] = {}
    for role, deps, model in (
        ("agent", agent, agent_model),
        ("judge", judge, judge.settings.judge_model),
    ):
        result = (await score_verifier(sub, deps, [model]))[model]
        out[role] = {"model": model, **result}
    return out


async def score_run(
    run_dir: Path,
    bundles: Mapping[str, DatasetBundle],
    judge: Deps,
    *,
    agent: Deps | None = None,
) -> dict:
    """Score every system of a run. Write and return `run_dir/scores.json`.

    All systems are scored with the same rules and the same judge. Each
    system block uses all of its own results. The `common` block uses only
    the ids that every system with results has finished (ERROR counts as
    finished). Paired differences are `agent` minus the other system, over
    the ids that both have.

    For a FEVER run, the `verifier` block holds the verifier metrics (kappa,
    claim-support precision and recall) of the agent model and the judge
    model. `agent` gives the deps of the agent provider. Without it, the judge
    deps are used for both models.
    """
    run_dir = Path(run_dir)
    meta = json.loads((run_dir / "run_meta.json").read_text(encoding="utf-8"))
    dataset = meta["dataset"]
    bundle = bundles[dataset]
    wanted = meta.get("example_ids")
    wanted_set = set(wanted) if wanted is not None else None
    examples = {
        ex.id: ex for ex in bundle.examples if wanted_set is None or ex.id in wanted_set
    }
    seed = int(meta.get("seed", 0))
    store = ResultStore(run_dir)
    answer_metrics = dataset != "fever"

    per_system: dict[str, dict[str, dict[str, float]]] = {}
    finished: dict[str, set[str]] = {}
    systems_out: dict[str, Any] = {}
    for system in meta["systems"]:
        results = store.load(system)
        per, errors, judge_errors = await _per_question(
            examples, results, judge, answer_metrics=answer_metrics
        )
        per_system[system] = per
        finished[system] = {i for i in results if i in examples}
        out: dict[str, Any] = {"n": len(finished[system])}
        for metric, values in per.items():
            out[metric] = _stat(list(values.values()), seed)
        out["errors"] = errors
        out["judge_errors"] = judge_errors
        systems_out[system] = out

    with_results = [s for s in finished if finished[s]]
    common_ids = (
        sorted(set.intersection(*(finished[s] for s in with_results)))
        if with_results
        else []
    )
    common_set = set(common_ids)
    common = {
        "ids": common_ids,
        "systems": {
            system: {
                m: _stat([v for i, v in per[m].items() if i in common_set], seed)
                for m in MAIN_METRICS
            }
            for system, per in per_system.items()
        },
    }

    paired: dict[str, dict[str, Any]] = {}
    if "agent" in per_system:
        agent_per = per_system["agent"]
        for system, per in per_system.items():
            if system == "agent":
                continue
            paired[system] = {
                m: _paired(agent_per[m], per[m], seed) for m in PAIRED_METRICS
            }

    scores = {
        "dataset": dataset,
        "split": meta.get("split"),
        "judge_model": judge.settings.judge_model,
        "systems": systems_out,
        "common": common,
        "paired": paired,
    }
    if dataset == "fever":
        agent_model = meta.get("agent_model") or judge.settings.agent_model
        scores["verifier"] = await _verifier_block(
            bundle, examples, agent or judge, judge, agent_model
        )
    (run_dir / "scores.json").write_text(json.dumps(scores, indent=2), encoding="utf-8")
    return scores


async def score_verifier(
    fever: DatasetBundle, deps: Deps, models: Sequence[str]
) -> dict:
    """Check the verifier against FEVER gold labels, one result per model.

    Only examples with gold evidence are used. The claim is checked against
    its gold passages. A failed call counts as a wrong prediction. Claim
    support is the precision and recall of the SUPPORTS label.
    """
    passages = {p.id: p for p in fever.corpus}
    usable = [ex for ex in fever.examples if ex.gold_passage_ids and ex.label]
    out: dict[str, Any] = {}
    for model in models:
        gold: list[str] = []
        pred: list[str] = []
        failed = 0
        for ex in usable:
            claim = Claim(ex.question, list(ex.gold_passage_ids))
            try:
                labeled = await verify_claims([claim], passages, deps, model=model)
                label = labeled[0].label
                pred.append(FEVER_MAP[label] if label is not None else VERIFIER_ERROR)
            except LLMFormatError:
                failed += 1
                pred.append(VERIFIER_ERROR)
            gold.append(str(ex.label))
        n = len(gold)
        per_label = classification_report(gold, pred, FEVER_LABELS)
        support = per_label["SUPPORTS"]
        out[model] = {
            "n": n,
            "failed": failed,
            "accuracy": sum(g == p for g, p in zip(gold, pred)) / n if n else None,
            "kappa": cohens_kappa(gold, pred) if n else None,
            "per_label": per_label,
            # Claim support: precision and recall of the SUPPORTS label.
            "claim_support": {
                "precision": support["precision"],
                "recall": support["recall"],
                "n_predicted": sum(p == "SUPPORTS" for p in pred),
                "n_gold": sum(g == "SUPPORTS" for g in gold),
            },
        }
    return out
