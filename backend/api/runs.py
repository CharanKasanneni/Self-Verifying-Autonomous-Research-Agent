"""Read scored benchmark run folders for the API."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.eval.report import common_systems, hypothesis_rows

RUN_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_LIST_KEYS = (
    "dataset",
    "split",
    "agent_model",
    "reasoning_effort",
    "judge_model",
    "n",
    "systems",
    "date",
)


def _read_json(path: Path) -> Any | None:
    """Return the parsed JSON of `path`, or None if it is missing or broken."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _inside(run_dir: Path, path: Path) -> Path | None:
    """Return the resolved `path` if it is inside `run_dir`, else None.

    `run_dir` must be resolved. A link to a file outside the run gives None.
    """
    try:
        resolved = path.resolve()
    except (OSError, ValueError):
        return None
    return resolved if resolved.is_relative_to(run_dir) else None


def _read_run_json(run_dir: Path, name: str) -> Any | None:
    """Return the parsed JSON of a file of the run, or None.

    A file that is missing, broken, or outside the run gives None.
    """
    path = _inside(run_dir, run_dir / name)
    return None if path is None else _read_json(path)


def _scored_run(run_dir: Path) -> tuple[dict, dict] | None:
    """Return (meta, scores) of a scored run, or None."""
    meta = _read_run_json(run_dir, "run_meta.json")
    scores = _read_run_json(run_dir, "scores.json")
    if not isinstance(meta, dict) or not isinstance(scores, dict):
        return None
    return meta, scores


def _run_dir(runs_dir: Path, run_id: str) -> Path | None:
    """Return the resolved folder of a run, or None if the id is not safe.

    The folder must be inside `runs_dir` after links are resolved.
    """
    if not RUN_ID.fullmatch(run_id):
        return None
    try:
        base = runs_dir.resolve()
        run_dir = (runs_dir / run_id).resolve()
    except (OSError, ValueError):
        return None
    if not run_dir.is_relative_to(base) or run_dir == base:
        return None
    return run_dir


def _date_key(date: Any) -> str:
    """Return the date for sorting. A value that is not a string sorts last."""
    return date if isinstance(date, str) else ""


def _as_list(value: Any) -> list:
    """Return `value` if it is a list, else an empty list."""
    return value if isinstance(value, list) else []


def list_runs(runs_dir: Path) -> list[dict]:
    """Return a summary of each scored run, newest date first."""
    try:
        folders = [p for p in runs_dir.iterdir() if p.is_dir()]
    except OSError:
        return []
    out: list[dict] = []
    for folder in folders:
        run_dir = _run_dir(runs_dir, folder.name)
        if run_dir is None:
            continue
        run = _scored_run(run_dir)
        if run is None:
            continue
        meta, _ = run
        out.append({"id": folder.name, **{k: meta.get(k) for k in _LIST_KEYS}})
    out.sort(key=lambda r: (_date_key(r["date"]), r["id"]), reverse=True)
    return out


def _system_view(result: dict) -> dict:
    """Return the fields of one result that the web app shows.

    The text of the passages is not included.
    """
    claims = [
        {
            "text": c.get("text"),
            "label": c.get("label"),
            "sources": [
                s for s in _as_list(c.get("passage_ids")) if isinstance(s, str)
            ],
        }
        for c in _as_list(result.get("claims"))
        if isinstance(c, dict)
    ]
    return {
        "status": result.get("status"),
        "answer": result.get("answer"),
        "short_answer": result.get("short_answer"),
        "claims": claims,
        "error": result.get("error"),
    }


def _read_results(run_dir: Path, systems: list) -> dict[str, dict[str, dict]]:
    """Return {system: {example id: result}} for the systems of the run.

    A broken line is skipped. A file of another name is not read. A file
    outside the run is not read.
    """
    out: dict[str, dict[str, dict]] = {}
    try:
        files = sorted((run_dir / "results").glob("*.jsonl"))
    except OSError:
        return out
    for path in files:
        if path.stem not in systems:
            continue
        inside = _inside(run_dir, path)
        if inside is None:
            continue
        rows: dict[str, dict] = {}
        try:
            lines = inside.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                row = json.loads(line)
                example_id, result = row["example_id"], row["result"]
            except (ValueError, KeyError, TypeError):
                continue
            if isinstance(example_id, str) and isinstance(result, dict):
                rows[example_id] = result
        out[path.stem] = rows
    return out


def _hypotheses(scores: dict) -> list[dict] | None:
    """The hypothesis rows of report.md, as data. None if the scores have a bad shape."""
    paired = scores.get("paired") or {}
    try:
        agent = common_systems(scores).get("agent")
        return hypothesis_rows(paired, agent if isinstance(agent, dict) else None)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def get_run(runs_dir: Path, run_id: str) -> dict | None:
    """Return {scores, meta, questions, hypotheses} of a scored run, or None."""
    run_dir = _run_dir(runs_dir, run_id)
    if run_dir is None:
        return None
    run = _scored_run(run_dir)
    if run is None:
        return None
    meta, scores = run
    gold = _read_run_json(run_dir, "questions.json")
    if not isinstance(gold, dict):
        gold = {}
    results = _read_results(run_dir, _as_list(meta.get("systems")))
    questions = []
    for example_id in _as_list(meta.get("example_ids")):
        if not isinstance(example_id, str):
            continue
        known = gold.get(example_id)
        if not isinstance(known, dict):
            known = {}
        systems = {
            name: _system_view(rows[example_id])
            for name, rows in results.items()
            if example_id in rows
        }
        # Without a questions file, use the question that a system stored.
        question = known.get("question")
        if question is None:
            question = next(
                (
                    rows[example_id]["question"]
                    for rows in results.values()
                    if isinstance(rows.get(example_id, {}).get("question"), str)
                ),
                None,
            )
        gold_answers = known.get("gold_answers")
        if not isinstance(gold_answers, list):
            gold_answers = None
        questions.append(
            {
                "id": example_id,
                "question": question,
                "gold_answers": gold_answers,
                "systems": systems,
            }
        )
    return {
        "scores": scores,
        "meta": meta,
        "questions": questions,
        "hypotheses": _hypotheses(scores),
    }
