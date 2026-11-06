"""Build a set of questions with an injected contradiction.

For each chosen question, we copy its gold passage.
In the copy, we replace the gold answer with the answer of another question.
The corpus then holds two passages that disagree.
The edited copy has a normal content-hash id and the source of the original.
Only `Example.injected_pair` tells which copy is edited.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, replace

from backend.eval.datasets import DatasetBundle, Example, passage_id
from backend.eval.metrics import normalize_answer
from backend.models import Passage


@dataclass(frozen=True)
class _Candidate:
    example: Example
    passage: Passage
    answer: str


@dataclass(frozen=True)
class _Option:
    owner_id: str
    answer: str
    norm: str


def _token_re(answer: str) -> re.Pattern[str]:
    """Return a pattern that matches the answer only as a whole token."""
    return re.compile(r"(?<!\w)" + re.escape(answer) + r"(?!\w)")


def _has_token(text: str, answer: str) -> bool:
    return _token_re(answer).search(text) is not None


def _find_candidate(ex: Example, passages: dict[str, Passage]) -> _Candidate | None:
    """Return the candidate if the first gold passage contains a gold answer.

    The answer must be a whole token. We skip the example if another gold
    answer would still be in the passage after we replace the chosen answer.
    """
    if not ex.answerable or not ex.gold_passage_ids:
        return None
    passage = passages.get(ex.gold_passage_ids[0])
    if passage is None:
        return None
    for answer in ex.gold_answers:
        if not answer or not _has_token(passage.text, answer):
            continue
        rest = _token_re(answer).sub(" ", passage.text)
        if any(a and a != answer and _has_token(rest, a) for a in ex.gold_answers):
            return None
        return _Candidate(ex, passage, answer)
    return None


def _pick_replacement(
    cand: _Candidate, options: list[_Option], rng: random.Random
) -> str | None:
    """Pick a new answer, or None if no answer is safe.

    A safe answer differs from the old one and is not empty.
    It is not in the passage text. The old answer is not in it.
    So the reverse replacement gives back the exact text.
    """
    old_norm = normalize_answer(cand.answer)
    order = list(range(len(options)))
    rng.shuffle(order)
    for i in order:
        opt = options[i]
        if opt.owner_id == cand.example.id or not opt.norm or opt.norm == old_norm:
            continue
        if opt.answer in cand.passage.text or cand.answer in opt.answer:
            continue
        return opt.answer
    return None


def make_injected_set(bundle: DatasetBundle, n: int, seed: int) -> DatasetBundle:
    """Return a bundle with up to `n` injected examples and up to `n` controls.

    A control never uses a passage that has an edited copy.
    """
    rng = random.Random(seed)
    passages = {p.id: p for p in bundle.corpus}
    eligible = [
        c for ex in bundle.examples if (c := _find_candidate(ex, passages)) is not None
    ]
    rng.shuffle(eligible)
    options = [
        _Option(c.example.id, c.answer, normalize_answer(c.answer)) for c in eligible
    ]

    injected: list[Example] = []
    # Original passage id -> edited copy. Each original gets one copy at most.
    edits: dict[str, Passage] = {}
    chosen: set[str] = set()
    for cand in eligible:
        if len(injected) >= n:
            break
        orig_id = cand.passage.id
        if orig_id in edits:
            continue
        new = _pick_replacement(cand, options, rng)
        if new is None:
            continue
        text = _token_re(cand.answer).sub(lambda _m, v=new: v, cand.passage.text)
        # The copy gets a normal content-hash id and the source of the original.
        # Thus no label in the prompt tells which copy is edited.
        edit_id = passage_id(cand.passage.title, text)
        edits[orig_id] = Passage(edit_id, text, cand.passage.source, cand.passage.title)
        ex = cand.example
        injected.append(
            replace(
                ex,
                id=f"{ex.id}#inj",
                gold_passage_ids=[*ex.gold_passage_ids, edit_id],
                injected_pair=(orig_id, edit_id),
            )
        )
        chosen.add(ex.id)

    edited_orig = set(edits)
    controls = [
        c.example
        for c in eligible
        if c.example.id not in chosen
        and not edited_orig & set(c.example.gold_passage_ids)
    ][:n]
    return DatasetBundle(
        name=f"{bundle.name}-injected",
        examples=[*injected, *controls],
        corpus=[*bundle.corpus, *edits.values()],
    )
