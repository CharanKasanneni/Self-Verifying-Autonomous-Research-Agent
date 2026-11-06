"""Daily call budget persisted to disk."""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

from backend.llm.base import LLMClient, LLMResponse


class BudgetExceeded(Exception):
    """The daily LLM call budget is used up."""


def _model_path(base: Path, model: str) -> Path:
    """Return the state file path for one model."""
    slug = re.sub(r"[^A-Za-z0-9._-]", "_", model)
    return base.parent / f"{base.stem}_{slug}{base.suffix}"


class BudgetLLM:
    """Count calls per model. The daily limit applies to each model."""

    def __init__(
        self,
        inner: LLMClient,
        *,
        daily_limit: int | None,
        state_path: Path,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
    ) -> None:
        self._inner = inner
        self._limit = daily_limit
        self._base = Path(state_path)
        self._today = today

    def _load(self, path: Path, day: str) -> int:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data["date"] == day:
                return int(data["count"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return 0

    def _save(self, path: Path, day: str, count: int) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"date": day, "count": count}, f)
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    async def aclose(self) -> None:
        """Close the inner client when it has a close method."""
        close = getattr(self._inner, "aclose", None)
        if close is not None:
            await close()

    async def complete(
        self, messages: list[dict[str, str]], *, model: str, json_mode: bool = False
    ) -> LLMResponse:
        if self._limit is not None:
            day = self._today().isoformat()
            path = _model_path(self._base, model)
            count = self._load(path, day)
            if count >= self._limit:
                raise BudgetExceeded(
                    f"Daily call budget of {self._limit} reached for model {model}"
                )
            try:
                self._save(path, day, count + 1)
            except OSError:
                # The file is locked (Windows). Lose one count, not the call.
                pass
        return await self._inner.complete(messages, model=model, json_mode=json_mode)
