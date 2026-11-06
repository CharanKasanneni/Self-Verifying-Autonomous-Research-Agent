"""Split page text into passages of a limited size."""

from __future__ import annotations

import re

from backend.models import Passage, passage_id

_PARAGRAPH = re.compile(r"\n\s*\n")
_SENTENCE_END = re.compile(r"(?<=[.?!])\s+")


def _cut_words(piece: str, max_chars: int) -> list[str]:
    """Cut a long piece on word bounds. A long word is cut by size."""
    out: list[str] = []
    cur = ""
    for word in piece.split():
        while len(word) > max_chars:
            if cur:
                out.append(cur)
                cur = ""
            out.append(word[:max_chars])
            word = word[max_chars:]
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= max_chars:
            cur = f"{cur} {word}"
        else:
            out.append(cur)
            cur = word
    if cur:
        out.append(cur)
    return out


def _pieces(text: str, max_chars: int) -> list[str]:
    """Split on paragraphs, then on sentences, then on words."""
    out: list[str] = []
    for para in _PARAGRAPH.split(text):
        para = " ".join(para.split())
        if not para:
            continue
        if len(para) <= max_chars:
            out.append(para)
            continue
        for sent in _SENTENCE_END.split(para):
            if len(sent) <= max_chars:
                out.append(sent)
            else:
                out.extend(_cut_words(sent, max_chars))
    return out


def chunk_text(text: str, max_chars: int = 1200) -> list[str]:
    """Split text into chunks of at most `max_chars` characters.

    Pieces are joined with a space, up to the limit. Empty text gives [].
    """
    if max_chars < 1:
        raise ValueError("max_chars must be 1 or more")
    chunks: list[str] = []
    cur = ""
    for piece in _pieces(text, max_chars):
        if not cur:
            cur = piece
        elif len(cur) + 1 + len(piece) <= max_chars:
            cur = f"{cur} {piece}"
        else:
            chunks.append(cur)
            cur = piece
    if cur:
        chunks.append(cur)
    return chunks


def to_passages(
    title: str, url: str, text: str, max_chars: int = 1200
) -> list[Passage]:
    """Make one passage for each chunk. The source of each is the page URL."""
    return [
        Passage(id=passage_id(title, c), text=c, source=url, title=title)
        for c in chunk_text(text, max_chars)
    ]
