"""Write report.md from scores.json and run_meta.json."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from backend.eval.scoring import hypothesis_verdict

BASELINES = ("single_pass", "agentic_rag")
ABLATIONS = ("agent_no_verify", "agent_no_gaps", "agent_serial")
NO_DATA = "no data"
H3_NOTE = (
    "agent_no_verify has no contradiction check, so its recall is 0 by design. "
    "Read the agent's absolute recall and false-positive rate."
)


def _fmt(stat: Mapping[str, Any] | None) -> str:
    """Format a stat as `0.512 [0.43, 0.59]`. Use "n/a" when there is no data."""
    if not stat:
        return "n/a"
    return f"{stat['mean']:.3f} [{stat['low']:.2f}, {stat['high']:.2f}]"


def _fmt_n(stat: Mapping[str, Any] | None) -> str:
    return str(stat["n"]) if stat else "0"


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return lines


def _metric_table(
    systems: Mapping[str, Any], metrics: Sequence[tuple[str, str]]
) -> list[str]:
    header = ["System", *[label for _, label in metrics], "n"]
    rows = []
    for name, s in systems.items():
        n = max((s[k]["n"] for k, _ in metrics if s.get(k)), default=0)
        rows.append([name, *[_fmt(s.get(k)) for k, _ in metrics], str(n)])
    return _table(header, rows)


def _verdict(diff: Mapping[str, Any] | None, *, lower_is_better: bool) -> str:
    if not diff:
        return NO_DATA
    ci = (float(diff["mean"]), float(diff["low"]), float(diff["high"]))
    return hypothesis_verdict(ci, lower_is_better=lower_is_better)


def _h2_verdict(
    correct: Mapping[str, Any] | None, wrong: Mapping[str, Any] | None
) -> str:
    """H2 needs more correct abstains and not more wrong abstains.

    If the wrong-abstain diff is higher for the agent (CI above 0), the
    agent abstains on answerable questions, and H2 is not supported.
    """
    verdict = _verdict(correct, lower_is_better=False)
    if verdict == NO_DATA:
        return NO_DATA
    if wrong and float(wrong["low"]) > 0:
        return "not supported (abstains on answerable questions)"
    return verdict


def _h3_verdict(recall: Mapping[str, Any] | None, fp: Mapping[str, Any] | None) -> str:
    """H3 uses the agent's absolute values, not the diff to agent_no_verify.

    "supported": the recall CI excludes 0, and the recall mean is greater than
    the upper CI bound of the false-positive rate. Without a false-positive
    rate (no controls), this cannot be shown, so H3 is "not supported".
    """
    if not recall:
        return NO_DATA
    if not fp:
        return "not supported"
    if float(recall["low"]) > 0 and float(recall["mean"]) > float(fp["high"]):
        return "supported"
    return "not supported"


def _h3_section(agent: Mapping[str, Any]) -> list[str]:
    recall = agent.get("contradiction_recall")
    fp = agent.get("contradiction_fp")
    rows = [
        ["agent", "Contradiction recall (injected)", _fmt(recall), _fmt_n(recall)],
        ["agent", "False positive rate (clean)", _fmt(fp), _fmt_n(fp)],
    ]
    return [
        H3_NOTE,
        "",
        *_table(["System", "Metric", "Mean [95% CI]", "n"], rows),
        "",
        (
            "H3 is supported only if the recall CI excludes 0 and the recall "
            "is greater than the upper CI bound of the false-positive rate."
        ),
        "",
        f"Verdict: {_h3_verdict(recall, fp)}",
    ]


HYPOTHESES = (
    ("H1", "Hallucination rate", "hallucination", BASELINES, True),
    ("H2", "Correct-abstain rate", "correct_abstain", BASELINES, False),
    ("H3", "Contradiction recall", "contradiction_recall", ("agent_no_verify",), False),
)


def _stat(stat: Mapping[str, Any] | None) -> dict[str, float] | None:
    """A copy of a stat with only mean, low, high and n. None if there is no data."""
    if not stat:
        return None
    return {k: stat[k] for k in ("mean", "low", "high", "n")}


def hypothesis_rows(
    paired: Mapping[str, Any], agent: Mapping[str, Any] | None = None
) -> list[dict[str, Any]]:
    """The rows of the hypothesis table, as data.

    Each row has: id, metric (label), comparison ("agent - <other>"), better
    ("lower" or "higher"), diff (stat or None), uses_guard (True for H2 only),
    guard (the wrong-abstain diff for H2, else None), and verdict.
    """
    rows: list[dict[str, Any]] = []
    for hid, label, metric, others, lower in HYPOTHESES:
        for other in others:
            diffs = paired.get(other) or {}
            diff = diffs.get(metric)
            guard = None
            if hid == "H2":
                guard = diffs.get("wrong_abstain")
                verdict = _h2_verdict(diff, guard)
            elif hid == "H3":
                # See the H3 section. The comparator has no contradiction check.
                a = agent or {}
                verdict = _h3_verdict(
                    a.get("contradiction_recall"), a.get("contradiction_fp")
                )
            else:
                verdict = _verdict(diff, lower_is_better=lower)
            rows.append(
                {
                    "id": hid,
                    "metric": label,
                    "comparison": f"agent - {other}",
                    "better": "lower" if lower else "higher",
                    "diff": _stat(diff),
                    "uses_guard": hid == "H2",
                    "guard": _stat(guard),
                    "verdict": verdict,
                }
            )
    return rows


def common_systems(scores: Mapping[str, Any]) -> Mapping[str, Any]:
    """The systems of the questions that every system finished, else all systems."""
    common: Mapping[str, Any] = scores.get("common") or {}
    return common.get("systems") or scores.get("systems", {})


def _hypotheses(
    paired: Mapping[str, Any], agent: Mapping[str, Any] | None = None
) -> list[str]:
    rows = [
        [
            r["id"],
            r["metric"],
            r["comparison"],
            r["better"],
            _fmt(r["diff"]),
            _fmt_n(r["diff"]),
            _fmt(r["guard"]) if r["uses_guard"] else "-",
            r["verdict"],
        ]
        for r in hypothesis_rows(paired, agent)
    ]
    header = [
        "H",
        "Metric",
        "Difference",
        "Better",
        "Mean [95% CI]",
        "n",
        "Wrong-abstain diff",
        "Verdict",
    ]
    return _table(header, rows)


def _ablations(paired: Mapping[str, Any]) -> list[str]:
    metrics = [
        ("exact_match", "Exact match"),
        ("f1", "F1"),
        ("hallucination", "Hallucination"),
        ("contradiction_recall", "Contradiction recall"),
    ]
    present = [a for a in ABLATIONS if a in paired]
    if not present:
        return ["No ablation results."]
    rows = [
        [f"agent - {a}", *[_fmt(paired[a].get(k)) for k, _ in metrics]] for a in present
    ]
    return _table(["Difference", *[label for _, label in metrics]], rows)


def _cost_table(systems: Mapping[str, Any]) -> list[str]:
    header = [
        "System",
        "LLM calls",
        "Cache-hit share",
        "Wall time (s)",
        "LLM latency (s)",
        "n",
        "n (uncached)",
    ]
    rows = [
        [
            name,
            _fmt(s.get("llm_calls")),
            _fmt(s.get("cache_hit_share")),
            _fmt(s.get("wall_s")),
            _fmt(s.get("llm_latency_s")),
            _fmt_n(s.get("llm_calls")),
            _fmt_n(s.get("wall_s")),
        ]
        for name, s in systems.items()
    ]
    return _table(header, rows)


def _num(value: Any, n: Any) -> str:
    """Format a value with its n, for example `0.500 (n=2)`."""
    shown = "n/a" if value is None else f"{float(value):.3f}"
    return f"{shown} (n={n})"


def _verifier_section(verifier: Mapping[str, Any]) -> list[str]:
    """FEVER: the verifier checked against the human labels (spec section 9)."""
    header = [
        "Role",
        "Model",
        "Kappa",
        "Claim-support precision",
        "Claim-support recall",
        "Accuracy",
        "n",
        "Failed calls",
    ]
    rows = []
    for role, v in verifier.items():
        cs = v.get("claim_support") or {}
        rows.append(
            [
                role,
                str(v.get("model", "n/a")),
                _num(v.get("kappa"), v.get("n", 0)),
                _num(cs.get("precision"), cs.get("n_predicted", 0)),
                _num(cs.get("recall"), cs.get("n_gold", 0)),
                _num(v.get("accuracy"), v.get("n", 0)),
                str(v.get("n", 0)),
                str(v.get("failed", 0)),
            ]
        )
    return [
        (
            "The verifier labels each claim against its gold evidence. The labels "
            "are compared with the FEVER labels. Claim support is the precision "
            "and recall of the SUPPORTS label. For precision, n is the number of "
            "SUPPORTS predictions. For recall, n is the number of SUPPORTS gold "
            "labels. Only the claims of this run that have gold evidence are "
            "used. The loader gives NOT ENOUGH INFO claims no gold evidence, so "
            "they are left out. "
            "A failed call counts as a wrong label."
        ),
        "",
        *_table(header, rows),
    ]


def _failed(systems: Mapping[str, Any]) -> list[str]:
    lines = []
    for name, s in systems.items():
        for ex_id in s.get("errors", []):
            lines.append(f"- {name}: `{ex_id}` (status error)")
        for ex_id in s.get("judge_errors", []):
            lines.append(
                f"- {name}: `{ex_id}` (judge error, left out of hallucination)"
            )
    return lines or ["None."]


def _commit_lines(meta: Mapping[str, Any]) -> list[str]:
    commits = meta.get("git_commits")
    if commits is None and "git_commit" in meta:
        commits = [{"commit": meta.get("git_commit"), "dirty": meta.get("git_dirty")}]
    commits = list(commits or [])

    def one(c: Mapping[str, Any]) -> str:
        dirty = c.get("dirty")
        state = "unknown" if dirty is None else ("dirty" if dirty else "clean")
        return f"{c.get('commit') or 'n/a'} ({state})"

    lines = [f"- Git commits: {', '.join(one(c) for c in commits) or 'n/a'}"]
    if len(commits) > 1 or any(c.get("dirty") for c in commits):
        lines.append(
            "- **Warning:** the results come from more than one commit or from "
            "a dirty tree. The code can differ between questions."
        )
    return lines


def write_report(run_dir: Path) -> Path:
    """Write `run_dir/report.md` and return its path."""
    run_dir = Path(run_dir)
    scores = json.loads((run_dir / "scores.json").read_text(encoding="utf-8"))
    meta = json.loads((run_dir / "run_meta.json").read_text(encoding="utf-8"))
    systems: Mapping[str, Any] = scores.get("systems", {})
    paired: Mapping[str, Any] = scores.get("paired", {})
    common: Mapping[str, Any] = scores.get("common") or {}
    main_systems: Mapping[str, Any] = common_systems(scores)
    n_common = len(common.get("ids", []))
    sizes = meta.get("sizes", {})
    agent_model = meta.get("agent_model", "n/a")
    # The judge that scored the run is in scores.json.
    judge_model = scores.get("judge_model") or meta.get("judge_model", "n/a")
    same = " (judge = agent model)" if judge_model == agent_model else ""
    scope = (
        f"The main tables use the {n_common} questions that every system "
        "finished. The per-system counts are in the Cost table. The errors "
        "are in Failed questions."
        if common
        else "The main tables use all results of each system."
    )

    out = [
        f"# Evaluation report: {meta.get('dataset')} ({meta.get('split')})",
        "",
        f"- Agent model: {agent_model}",
        f"- Reasoning effort: {meta.get('reasoning_effort') or 'default'}",
        f"- Judge model: {judge_model}{same}",
        f"- Seed: {meta.get('seed', 'n/a')}",
        f"- Source: {meta.get('source', 'n/a')}",
        (
            f"- Pool: {meta.get('pool', 'n/a')} rows requested, "
            f"{sizes.get('pool_examples', 'n/a')} examples loaded; "
            f"dev size {meta.get('dev_size', 'n/a')}; "
            f"{sizes.get('split_examples', 'n/a')} examples in the split; "
            f"{sizes.get('selected', meta.get('n', 'n/a'))} selected"
        ),
        f"- Split file sha256: {meta.get('split_sha256') or 'n/a'}",
        f"- Retest: {'yes' if meta.get('retest') else 'no'}",
        f"- Systems: {', '.join(meta.get('systems', []))}",
        f"- Date: {meta.get('date', 'n/a')}",
        *_commit_lines(meta),
        "",
        (
            "Values are `mean [low, high]` with a 95% CI (bootstrap). Differences "
            "are paired by question id and use only the ids that both systems have. "
            "Abstained answers score 0 on exact match and F1. An error answer "
            "gets the worst value on every metric: 0 on exact match, F1, correct "
            "abstain and contradiction recall, and 1 on wrong abstain, "
            "hallucination and false positive rate."
        ),
        "",
        scope,
        "",
        "## Exact match",
        "",
        *_metric_table(main_systems, [("exact_match", "Exact match")]),
        "",
        "## F1",
        "",
        *_metric_table(main_systems, [("f1", "F1")]),
        "",
        "## Abstention",
        "",
        *_metric_table(
            main_systems,
            [
                ("correct_abstain", "Correct abstain (unanswerable)"),
                ("wrong_abstain", "Wrong abstain (answerable)"),
            ],
        ),
        "",
        "## Hallucination",
        "",
        (
            "Share of claims that the judge did not label as supported. "
            "Mean over questions that have claims, plus the error answers, "
            "which count as 1."
        ),
        "",
        *_metric_table(main_systems, [("hallucination", "Hallucination rate")]),
        "",
        "## Contradictions",
        "",
        *_metric_table(
            main_systems,
            [
                ("contradiction_recall", "Recall (injected)"),
                ("contradiction_fp", "False positive rate (clean)"),
            ],
        ),
        "",
        *(
            ["## FEVER verifier", "", *_verifier_section(scores["verifier"]), ""]
            if scores.get("verifier")
            else []
        ),
        "## Cost",
        "",
        "Latency uses only uncached questions. Use a fresh CACHE_DIR for timing runs.",
        "",
        *_cost_table(systems),
        "",
        "## Ablations",
        "",
        *_ablations(paired),
        "",
        "## Hypotheses",
        "",
        *_hypotheses(paired, main_systems.get("agent")),
        "",
        "The H3 verdict does not use the diff. See the H3 section.",
        "",
        "## H3: contradiction detection",
        "",
        *_h3_section(main_systems.get("agent") or {}),
        "",
        "## Failed questions",
        "",
        *_failed(systems),
        "",
    ]
    path = run_dir / "report.md"
    path.write_text("\n".join(out), encoding="utf-8")
    return path
