"""Metrics and statistics used to compare the agent with baselines."""

from __future__ import annotations

import re
import string
from collections import Counter
from collections.abc import Sequence

import numpy as np

from backend.models import ClaimLabel

_ARTICLES = re.compile(r"\b(a|an|the)\b")
_PUNCT = set(string.punctuation)


def normalize_answer(s: str) -> str:
    """Lowercase, remove punctuation and articles, collapse spaces."""
    s = s.lower()
    s = "".join(ch for ch in s if ch not in _PUNCT)
    s = _ARTICLES.sub(" ", s)
    return " ".join(s.split())


def exact_match(pred: str, golds: Sequence[str]) -> float:
    """Return 1.0 if the answer equals any gold answer after normalizing."""
    p = normalize_answer(pred)
    return 1.0 if any(p == normalize_answer(g) for g in golds) else 0.0


def _f1_single(pred: str, gold: str) -> float:
    p = normalize_answer(pred).split()
    g = normalize_answer(gold).split()
    if not p and not g:
        return 1.0
    if not p or not g:
        return 0.0
    common = sum((Counter(p) & Counter(g)).values())
    if common == 0:
        return 0.0
    precision = common / len(p)
    recall = common / len(g)
    return 2 * precision * recall / (precision + recall)


def f1(pred: str, golds: Sequence[str]) -> float:
    """Return the best token F1 over all gold answers."""
    return max((_f1_single(pred, g) for g in golds), default=0.0)


def cohens_kappa(a: Sequence[str], b: Sequence[str]) -> float:
    """Return Cohen's kappa. If chance agreement is 1, return 1.0 or 0.0."""
    if len(a) != len(b):
        raise ValueError("a and b must have the same length")
    n = len(a)
    if n == 0:
        return 1.0
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in ca) / (n * n)
    if pe == 1.0:
        return 1.0 if po == 1.0 else 0.0
    return (po - pe) / (1.0 - pe)


def classification_report(
    y_true: Sequence[str], y_pred: Sequence[str], labels: Sequence[str]
) -> dict[str, dict[str, float | None]]:
    """Return precision and recall for each label. Use None if undefined."""
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have the same length")
    report: dict[str, dict[str, float | None]] = {}
    for label in labels:
        tp = sum(t == label and p == label for t, p in zip(y_true, y_pred))
        n_pred = sum(p == label for p in y_pred)
        n_true = sum(t == label for t in y_true)
        report[label] = {
            "precision": tp / n_pred if n_pred else None,
            "recall": tp / n_true if n_true else None,
        }
    return report


def _percentile_ci(
    means: np.ndarray, lo_bound: float, hi_bound: float, alpha: float
) -> tuple[float, float]:
    low = float(np.percentile(means, 100 * alpha / 2))
    high = float(np.percentile(means, 100 * (1 - alpha / 2)))
    return max(low, lo_bound), min(high, hi_bound)


def bootstrap_ci(
    values: Sequence[float],
    n_boot: int = 10_000,
    seed: int = 0,
    alpha: float = 0.05,
) -> tuple[float, float, float]:
    """Return the sample mean and a percentile bootstrap interval."""
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        raise ValueError("values must not be empty")
    lo_v, hi_v = float(arr.min()), float(arr.max())
    if lo_v == hi_v:
        return lo_v, lo_v, hi_v
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, arr.size, size=(n_boot, arr.size))
    low, high = _percentile_ci(arr[idx].mean(axis=1), lo_v, hi_v, alpha)
    mean = min(max(float(arr.mean()), lo_v), hi_v)
    return mean, low, high


def paired_bootstrap_diff(
    a: Sequence[float],
    b: Sequence[float],
    n_boot: int = 10_000,
    seed: int = 0,
    alpha: float = 0.05,
) -> tuple[float, float, float]:
    """Return mean of a - b and a paired bootstrap interval."""
    if len(a) != len(b):
        raise ValueError("a and b must have the same length")
    diff = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    return bootstrap_ci(diff, n_boot=n_boot, seed=seed, alpha=alpha)


def hallucination_rate(labels: Sequence[ClaimLabel]) -> float | None:
    """Return the share of claims that are not SUPPORTED. None if no claims."""
    if not labels:
        return None
    return sum(label != ClaimLabel.SUPPORTED for label in labels) / len(labels)


def _rate(hits: int, total: int) -> float | None:
    return hits / total if total else None


def abstention_rates(
    pairs: Sequence[tuple[bool, bool]],
) -> dict[str, float | None]:
    """Pairs are (answerable, abstained). Return correct and wrong abstain rates."""
    unanswerable = [abst for ans, abst in pairs if not ans]
    answerable = [abst for ans, abst in pairs if ans]
    return {
        "correct_abstain_rate": _rate(sum(unanswerable), len(unanswerable)),
        "wrong_abstain_rate": _rate(sum(answerable), len(answerable)),
    }


def contradiction_metrics(
    records: Sequence[tuple[bool, bool, bool]],
) -> dict[str, float | None]:
    """Records are (injected, flagged_expected_pair, flagged_any)."""
    injected = [r for r in records if r[0]]
    clean = [r for r in records if not r[0]]
    return {
        "recall": _rate(sum(r[1] for r in injected), len(injected)),
        "false_positive_rate": _rate(sum(r[2] for r in clean), len(clean)),
    }
