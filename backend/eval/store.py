"""Append-only store for per-question results, one JSONL file per system."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path

from backend.models import ResearchResult


class ResultStore:
    """Keep results in `run_dir/results/<system>.jsonl`.

    Each line is {"example_id": ..., "result": ...}. A line that does not parse
    (for example, a line cut short by a crash) is ignored. If an id occurs
    more than one time, the last line wins.
    """

    def __init__(
        self, run_dir: Path, on_first_append: Callable[[], None] | None = None
    ) -> None:
        """`on_first_append` runs one time, after the first line is on disk."""
        self.run_dir = Path(run_dir)
        self._on_first_append = on_first_append

    def _path(self, system: str) -> Path:
        return self.run_dir / "results" / f"{system}.jsonl"

    def _rows(self, system: str) -> list[dict]:
        path = self._path(system)
        if not path.exists():
            return []
        rows = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and "example_id" in row and "result" in row:
                    rows.append(row)
        return rows

    def done_ids(self, system: str) -> set[str]:
        return {str(r["example_id"]) for r in self._rows(system)}

    def append(self, system: str, example_id: str, result: ResearchResult) -> None:
        """Write one JSON line and flush it to disk."""
        path = self._path(system)
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(
            {"example_id": example_id, "result": result.to_dict()}, ensure_ascii=False
        )
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())
        hook, self._on_first_append = self._on_first_append, None
        if hook is not None:
            hook()

    def load(self, system: str) -> dict[str, ResearchResult]:
        out: dict[str, ResearchResult] = {}
        for r in self._rows(system):
            try:
                out[str(r["example_id"])] = ResearchResult.from_dict(r["result"])
            except (KeyError, TypeError, ValueError):
                continue
        return out
