"""Harness CLI: run systems, score a run, write the report.

Usage: python -m backend.eval.cli run|score|report ...
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import subprocess
import sys
from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend.config import (
    ROOT,
    ConfigError,
    Settings,
    judge_settings,
    load_settings,
)
from backend.deps import Deps
from backend.eval.datasets import (
    DatasetBundle,
    Example,
    load_dataset_bundle,
    order_examples,
    split_dev_test,
)
from backend.eval.injected import make_injected_set
from backend.eval.report import write_report
from backend.eval.runner import run_systems
from backend.eval.scoring import score_run
from backend.eval.store import ResultStore
from backend.llm.budget import BudgetExceeded
from backend.llm.factory import build_llm
from backend.llm.retry import ProviderConfigError, RetryableError
from backend.retrieval.local import LocalCorpusRetriever
from backend.systems import SYSTEMS

DATASETS = ("hotpotqa", "squad2", "fever", "injected")
DEFAULT_SYSTEMS = "agent,single_pass,agentic_rag"
EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_STOPPED = 3
# These fields must stay the same when a run directory is used again.
_FIXED_META = (
    "dataset",
    "split",
    "seed",
    "source",
    "pool",
    "dev_size",
    "agent_model",
    "reasoning_effort",
    "split_sha256",
)
_STOP_TEXT = {
    "budget": "the daily call budget is used up",
    "provider": "the provider failed after all retries (rate limit or network)",
    "config": (
        "the provider refused the request (401, 403 or 404). Check the API key, "
        "the base URL and the model name"
    ),
}
SAME_MODEL_WARNING = (
    "Warning: the judge model is the same as the agent model. "
    "The judge can prefer its own answers."
)


def _git_info() -> tuple[str, bool | None]:
    """Return (commit, dirty). Commit is "" and dirty is None if git fails."""
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return "", None
    return commit, bool(status.strip())


def base_dataset(dataset: str) -> str:
    """The dataset that owns the dev split. `injected` uses the squad2 split."""
    return "squad2" if dataset == "injected" else dataset


def base_id(example_id: str) -> str:
    """The id before any "#". So `x` and `x#inj` have the same base id."""
    return example_id.split("#", 1)[0]


def _suffix(seed: int, source: str) -> str:
    # Fixture runs get their own names, so they never change the real split.
    return f"seed{seed}" + ("" if source == "hf" else f"_{source}")


def split_by_dev_ids(
    examples: Sequence[Example], dev_ids: Iterable[str], seed: int
) -> tuple[list[Example], list[Example]]:
    """Dev: the examples whose base id is in `dev_ids`. Test: all others."""
    dev_set = set(dev_ids)
    ordered = order_examples(examples, seed)
    dev = [ex for ex in ordered if base_id(ex.id) in dev_set]
    test = [ex for ex in ordered if base_id(ex.id) not in dev_set]
    return dev, test


def _load_bundles(
    dataset: str, *, pool: int, seed: int, source: str, fixture_dir: Path
) -> tuple[DatasetBundle, DatasetBundle]:
    """Return (bundle to run, base bundle that owns the dev split)."""
    base = load_dataset_bundle(
        base_dataset(dataset),
        n_pool=pool,
        seed=seed,
        source=source,
        fixture_dir=fixture_dir,
    )
    if dataset == "injected":
        return make_injected_set(base, n=pool // 2, seed=seed), base
    return base, base


def _bundle_from_meta(meta: dict[str, Any]) -> DatasetBundle:
    bundle, _ = _load_bundles(
        meta["dataset"],
        pool=int(meta["pool"]),
        seed=int(meta["seed"]),
        source=meta["source"],
        fixture_dir=Path(meta.get("fixture_dir") or ROOT / "tests" / "fixtures"),
    )
    return bundle


def _split_path(runs_dir: Path, args: argparse.Namespace) -> Path:
    name = base_dataset(args.dataset)
    return runs_dir / "splits" / f"{name}_{_suffix(args.seed, args.source)}.json"


def _dev_ids(
    runs_dir: Path, base: DatasetBundle, args: argparse.Namespace
) -> tuple[set[str], str]:
    """Read the fixed dev split, or write it on the first dev run.

    Return (dev base ids, sha256 of the split file).
    """
    name = base_dataset(args.dataset)
    path = _split_path(runs_dir, args)
    if not path.exists():
        dev, _ = split_dev_test(base.examples, args.seed, args.dev_size)
        data = {
            "dataset": name,
            "seed": args.seed,
            "source": args.source,
            "dev_size": args.dev_size,
            "dev_ids": sorted({base_id(ex.id) for ex in dev}),
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"Wrote split file {path} (dev size {len(data['dev_ids'])})")
    raw = path.read_bytes()
    return set(json.loads(raw)["dev_ids"]), hashlib.sha256(raw).hexdigest()


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m backend.eval.cli")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--run-id", required=True)
        sp.add_argument("--runs-dir", type=Path, default=ROOT / "runs")

    run = sub.add_parser("run", help="Run systems on a dataset split.")
    common(run)
    run.add_argument("--dataset", choices=DATASETS, required=True)
    run.add_argument("--split", choices=("dev", "test"), required=True)
    run.add_argument("--n", type=int, required=True)
    run.add_argument("--systems", default=DEFAULT_SYSTEMS)
    run.add_argument("--seed", type=int, default=0)
    run.add_argument("--source", choices=("hf", "fixtures"), default="hf")
    run.add_argument("--pool", type=int, default=600)
    run.add_argument(
        "--dev-size",
        type=int,
        default=100,
        help="Used only when the split file does not exist yet.",
    )
    run.add_argument("--concurrency", type=int, default=2)
    run.add_argument("--fixture-dir", type=Path, default=ROOT / "tests" / "fixtures")
    run.add_argument(
        "--retest",
        action="store_true",
        help="Allow a second test run id for the same dataset and seed.",
    )

    common(sub.add_parser("score", help="Score a finished run."))
    common(sub.add_parser("report", help="Write report.md for a scored run."))
    return p


def _err(msg: str) -> None:
    print(msg, file=sys.stderr)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


async def _run(args: argparse.Namespace, deps: Deps) -> int:
    systems = [s.strip() for s in args.systems.split(",") if s.strip()]
    unknown = [s for s in systems if s not in SYSTEMS]
    if unknown:
        _err(f"Unknown systems: {', '.join(unknown)}")
        return EXIT_CONFIG
    if deps.settings.judge_model == deps.settings.agent_model:
        _err(SAME_MODEL_WARNING)
    runs_dir = Path(args.runs_dir)
    run_dir = runs_dir / args.run_id
    meta_path = run_dir / "run_meta.json"
    old = _read_json(meta_path)

    # Only a dev run writes the split file, so a test run cannot fix the split.
    if args.split == "test" and not _split_path(runs_dir, args).exists():
        _err(
            f"No split file at {_split_path(runs_dir, args)}. Do a dev run first "
            "(--split dev) to fix the dev split."
        )
        return EXIT_CONFIG
    # A test split runs one time per dataset and seed.
    ledger_path = runs_dir / "test_ledger.json"
    ledger = _read_json(ledger_path)
    key = f"{args.dataset}_{_suffix(args.seed, args.source)}"
    first_id = ledger.get(key)
    retest = bool(old.get("retest"))
    if args.split == "test" and first_id is not None and first_id != args.run_id:
        if not (args.retest or retest):
            _err(
                f"The test split of {key} was already run as {first_id}. "
                "Use --retest to run it again."
            )
            return EXIT_CONFIG
        retest = True

    bundle, base = _load_bundles(
        args.dataset,
        pool=args.pool,
        seed=args.seed,
        source=args.source,
        fixture_dir=args.fixture_dir,
    )
    dev_ids, split_sha = _dev_ids(runs_dir, base, args)
    dev, test = split_by_dev_ids(bundle.examples, dev_ids, args.seed)
    split = dev if args.split == "dev" else test
    selected = [ex.id for ex in split[: max(args.n, 0)]]

    commit, dirty = _git_info()
    meta: dict[str, Any] = {
        "dataset": args.dataset,
        "split": args.split,
        "n": args.n,
        "systems": systems,
        "seed": args.seed,
        "source": args.source,
        "fixture_dir": str(args.fixture_dir) if args.source == "fixtures" else None,
        "pool": args.pool,
        "dev_size": args.dev_size,
        "split_sha256": split_sha,
        "retest": retest,
        "example_ids": selected,
        "agent_model": deps.settings.agent_model,
        "reasoning_effort": deps.settings.reasoning_effort,
        "judge_model": deps.settings.judge_model,
        "date": datetime.now(UTC).isoformat(),
        "git_commits": [{"commit": commit, "dirty": dirty}],
    }
    if old:
        changed = [k for k in _FIXED_META if old.get(k) != meta[k]]
        if changed:
            _err(
                f"Run {args.run_id} exists with other values for: "
                f"{', '.join(changed)}. Use a new run id."
            )
            return EXIT_CONFIG
        meta["systems"] = list(dict.fromkeys([*old.get("systems", []), *systems]))
        meta["example_ids"] = list(dict.fromkeys([*old["example_ids"], *selected]))
        commits = list(old.get("git_commits", []))
        if meta["git_commits"][0] not in commits:
            commits.append(meta["git_commits"][0])
        meta["git_commits"] = commits
        meta["date"] = old.get("date", meta["date"])
    wanted = set(meta["example_ids"])
    to_run = [ex for ex in split if ex.id in wanted]
    meta["sizes"] = {
        "pool_examples": len(bundle.examples),
        "split_examples": len(split),
        "selected": len(to_run),
    }
    run_dir.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    def write_ledger() -> None:
        # Read the ledger again: write only this key, keep all others.
        current = _read_json(ledger_path)
        current.setdefault(key, args.run_id)
        ledger_path.write_text(json.dumps(current, indent=2), encoding="utf-8")

    # A test run uses up the test split only when its first result is stored.
    # So a run that stops before any result (for example, a bad key) can run
    # again with another run id.
    on_first = write_ledger if args.split == "test" and first_id is None else None
    run_deps = replace(deps, retriever=LocalCorpusRetriever(bundle.corpus))
    store = ResultStore(run_dir, on_first_append=on_first)
    outcomes = await run_systems(
        systems, to_run, run_deps, store, concurrency=args.concurrency
    )
    for system, out in outcomes.items():
        print(
            f"{system}: done={out.done} skipped={out.skipped} "
            f"errors={out.errors} stopped={out.stopped}"
        )
    reasons = [o.reason for o in outcomes.values() if o.stopped]
    # A config stop wins: a resume does not help until the config is fixed.
    if "config" in reasons:
        _err(f"Stopped: {_STOP_TEXT['config']}. Then run the same command again.")
        return EXIT_CONFIG
    if reasons:
        _err(f"Stopped: {_STOP_TEXT[reasons[0]]}. Run the same command to resume.")
        return EXIT_STOPPED
    return EXIT_OK


def _write_questions(
    run_dir: Path, meta: dict[str, Any], bundle: DatasetBundle
) -> None:
    """Write questions.json: the question and gold answers of each run example.

    The web app uses it to show the gold answers. The write is atomic.
    """
    by_id = {ex.id: ex for ex in bundle.examples}
    questions = {
        eid: {
            "question": by_id[eid].question,
            "gold_answers": list(by_id[eid].gold_answers),
            "answerable": by_id[eid].answerable,
            "label": by_id[eid].label,
        }
        for eid in meta["example_ids"]
        if eid in by_id
    }
    path = run_dir / "questions.json"
    tmp = path.with_suffix(".json.tmp")
    try:
        tmp.write_text(
            json.dumps(questions, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        tmp.replace(path)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        _err(f"Warning: could not write {path} ({e}). The scores are not changed.")


async def _score(run_dir: Path, judge: Deps, agent: Deps | None = None) -> int:
    """Score a run with the judge.

    For FEVER, the verifier metrics also use `agent` (the agent provider).
    """
    meta = json.loads((run_dir / "run_meta.json").read_text(encoding="utf-8"))
    if judge.settings.judge_model == meta.get("agent_model"):
        _err(SAME_MODEL_WARNING)
    bundle = _bundle_from_meta(meta)
    try:
        await score_run(run_dir, {meta["dataset"]: bundle}, judge, agent=agent)
    except ProviderConfigError:
        _err(
            "Stopped: the judge provider (or, for FEVER, the agent provider of "
            "the verifier check) refused the request (401, 403 or 404). Check "
            "the judge API key, base URL and model name, and for FEVER also the "
            "agent API key, base URL and model name."
        )
        return EXIT_CONFIG
    except (BudgetExceeded, RetryableError) as e:
        reason = "budget" if isinstance(e, BudgetExceeded) else "provider"
        _err(
            f"Stopped: for the judge or the verifier check, {_STOP_TEXT[reason]}. "
            "Run score again to resume. The replies are cached."
        )
        return EXIT_STOPPED
    _write_questions(run_dir, meta, bundle)
    print(f"Wrote {run_dir / 'scores.json'}")
    return EXIT_OK


def build_deps(settings: Settings) -> tuple[Deps, Deps]:
    """Return (agent deps, judge deps). The judge uses its own settings."""
    empty = LocalCorpusRetriever([])
    js = judge_settings(settings)
    return Deps(build_llm(settings), empty, settings), Deps(build_llm(js), empty, js)


def main(argv: list[str], *, deps: Deps | None = None) -> int:
    """Run the CLI. Return the exit code.

    When `deps` is given (tests), it is used for the systems and as the judge.
    """
    args = _parser().parse_args(argv)
    run_dir = Path(args.runs_dir) / args.run_id
    if args.command == "report":
        print(f"Wrote {write_report(run_dir)}")
        return EXIT_OK

    if deps is None:
        try:
            settings = load_settings()
        except ConfigError as e:
            _err(f"Configuration error: {e}")
            return EXIT_CONFIG
        agent_deps, judge_deps = build_deps(settings)
    else:
        agent_deps = judge_deps = deps

    if args.command == "run":
        return asyncio.run(_run(args, agent_deps))
    return asyncio.run(_score(run_dir, judge_deps, agent_deps))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
