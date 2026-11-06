"""Dataset loaders, dev/test splits, and corpus building for the evaluation."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.models import Passage, passage_id

FEVER_LABELS = ("SUPPORTS", "REFUTES", "NOT ENOUGH INFO")

# Hub id, config, and split for each dataset.
_HF_SOURCES: dict[str, tuple[str, str | None, str]] = {
    "hotpotqa": ("hotpotqa/hotpot_qa", "distractor", "validation"),
    "squad2": ("rajpurkar/squad_v2", None, "validation"),
    "fever": ("copenlu/fever_gold_evidence", None, "validation"),
}


@dataclass(frozen=True)
class Example:
    """One question with its gold answers and gold passages."""

    id: str
    dataset: str
    question: str
    gold_answers: list[str]
    answerable: bool = True
    label: str | None = None
    gold_passage_ids: list[str] = field(default_factory=list)
    injected_pair: tuple[str, str] | None = None


@dataclass
class DatasetBundle:
    """A list of examples and the passages that they use."""

    name: str
    examples: list[Example]
    corpus: list[Passage]


class _Corpus:
    """Collect passages. Keep one copy of each passage."""

    def __init__(self, source: str) -> None:
        self.source = source
        self._by_id: dict[str, Passage] = {}

    def add(self, title: str, text: str) -> str:
        pid = passage_id(title, text)
        if pid not in self._by_id:
            self._by_id[pid] = Passage(pid, text, self.source, title)
        return pid

    def passages(self) -> list[Passage]:
        return list(self._by_id.values())


def _dedupe(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))


def order_examples(examples: Sequence[Example], seed: int) -> list[Example]:
    """Sort examples by a hash of the seed and the base id.

    The base id is the id before any "#". So `x` and `x#inj` stay together.
    Input order does not matter.
    """

    def key(ex: Example) -> str:
        base = ex.id.split("#", 1)[0]
        return hashlib.sha1(f"{seed}:{base}".encode()).hexdigest()

    return sorted(examples, key=lambda ex: (key(ex), ex.id))


def split_dev_test(
    examples: Sequence[Example], seed: int, dev_size: int
) -> tuple[list[Example], list[Example]]:
    """Split into dev (the first `dev_size` after ordering) and test (the rest)."""
    if dev_size < 0:
        raise ValueError("dev_size must not be negative")
    ordered = order_examples(examples, seed)
    return ordered[:dev_size], ordered[dev_size:]


def hotpotqa_from_rows(rows: Iterable[Mapping[str, Any]]) -> DatasetBundle:
    """Build a bundle from HotpotQA distractor rows."""
    corpus = _Corpus("hotpotqa")
    examples: list[Example] = []
    for row in rows:
        ctx = row["context"]
        ids_by_title: dict[str, list[str]] = {}
        order: list[str] = []
        for title, sentences in zip(ctx["title"], ctx["sentences"]):
            pid = corpus.add(title, " ".join(s.strip() for s in sentences))
            ids_by_title.setdefault(title, []).append(pid)
            order.append(title)
        support = set(row["supporting_facts"]["title"])
        gold = _dedupe(
            pid for title in order if title in support for pid in ids_by_title[title]
        )
        examples.append(
            Example(
                id=f"hotpotqa:{row['id']}",
                dataset="hotpotqa",
                question=row["question"],
                gold_answers=[row["answer"]],
                gold_passage_ids=gold,
            )
        )
    return DatasetBundle("hotpotqa", examples, corpus.passages())


def squad2_from_rows(rows: Iterable[Mapping[str, Any]]) -> DatasetBundle:
    """Build a bundle from SQuAD 2.0 rows. An empty answer list means unanswerable."""
    corpus = _Corpus("squad2")
    examples: list[Example] = []
    for row in rows:
        pid = corpus.add(row["title"], row["context"])
        answers = _dedupe(row["answers"]["text"])
        examples.append(
            Example(
                id=f"squad2:{row['id']}",
                dataset="squad2",
                question=row["question"],
                gold_answers=answers,
                answerable=bool(answers),
                gold_passage_ids=[pid],
            )
        )
    return DatasetBundle("squad2", examples, corpus.passages())


def fever_title(raw: str) -> str:
    """Change a FEVER page title into plain text."""
    return (
        raw.replace("_", " ")
        .replace("-LRB-", "(")
        .replace("-RRB-", ")")
        .replace("-COLON-", ":")
    )


def normalize_fever_label(raw: str) -> str:
    """Return one of SUPPORTS, REFUTES, NOT ENOUGH INFO."""
    label = raw.strip().upper().replace("_", " ")
    if label == "NEI":
        label = "NOT ENOUGH INFO"
    if label not in FEVER_LABELS:
        raise ValueError(f"unknown FEVER label: {raw!r}")
    return label


def fever_from_rows(rows: Iterable[Mapping[str, Any]]) -> DatasetBundle:
    """Build a bundle from FEVER rows. Evidence sentences become passages."""
    corpus = _Corpus("fever")
    examples: list[Example] = []
    for row in rows:
        label = normalize_fever_label(row["label"])
        ids = [
            corpus.add(fever_title(str(ev[0])), str(ev[2]))
            for ev in row["evidence"]
            if len(ev) >= 3 and str(ev[2]).strip()
        ]
        has_gold = label != "NOT ENOUGH INFO"
        if has_gold and not ids:
            continue  # No usable evidence text. We cannot score this claim.
        examples.append(
            Example(
                id=f"fever:{row['id']}",
                dataset="fever",
                question=row["claim"],
                gold_answers=[label],
                answerable=has_gold,
                label=label,
                gold_passage_ids=_dedupe(ids) if has_gold else [],
            )
        )
    return DatasetBundle("fever", examples, corpus.passages())


_BUILDERS: dict[str, Callable[[Iterable[Mapping[str, Any]]], DatasetBundle]] = {
    "hotpotqa": hotpotqa_from_rows,
    "squad2": squad2_from_rows,
    "fever": fever_from_rows,
}


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _hf_rows(name: str, n_pool: int, seed: int) -> list[Mapping[str, Any]]:
    from backend.config import apply_cache_env

    apply_cache_env()
    from datasets import load_dataset

    hub_id, config, split = _HF_SOURCES[name]
    ds = (
        load_dataset(hub_id, config, split=split)
        if config
        else load_dataset(hub_id, split=split)
    )
    ds = ds.shuffle(seed=seed).select(range(min(n_pool, len(ds))))
    return list(ds)


def load_dataset_bundle(
    name: str,
    *,
    n_pool: int,
    seed: int,
    source: str = "hf",
    fixture_dir: Path | None = None,
) -> DatasetBundle:
    """Load `n_pool` rows of a dataset.

    Use source="hf" to sample from Hugging Face.
    Use source="fixtures" to read `fixture_dir/<name>.jsonl`.
    """
    if name not in _BUILDERS:
        raise ValueError(f"unknown dataset: {name!r}")
    if source == "hf":
        rows: list[Mapping[str, Any]] = _hf_rows(name, n_pool, seed)
    elif source == "fixtures":
        if fixture_dir is None:
            raise ValueError("fixture_dir is required when source='fixtures'")
        rows = _read_jsonl(Path(fixture_dir) / f"{name}.jsonl")[:n_pool]
    else:
        raise ValueError(f"unknown source: {source!r}")
    return _BUILDERS[name](rows)
