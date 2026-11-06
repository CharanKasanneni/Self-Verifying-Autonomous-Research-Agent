"""Disk cache wrapper for LLM clients."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

from backend.llm.base import LLMClient, LLMResponse


class CachedLLM:
    def __init__(self, inner: LLMClient, cache_dir: Path, *, variant: str = "") -> None:
        # A non-empty variant goes into the key. An empty one keeps the old keys.
        self._variant = variant
        self._inner = inner
        self._dir = Path(cache_dir)

    @staticmethod
    def _key(
        messages: list[dict[str, str]],
        model: str,
        json_mode: bool,
        variant: str = "",
    ) -> str:
        fields: dict[str, object] = {
            "model": model,
            "messages": messages,
            "json_mode": json_mode,
            "temperature": 0,
        }
        if variant:
            fields["variant"] = variant
        payload = json.dumps(
            fields,
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    async def aclose(self) -> None:
        """Close the inner client when it has a close method."""
        close = getattr(self._inner, "aclose", None)
        if close is not None:
            await close()

    async def complete(
        self, messages: list[dict[str, str]], *, model: str, json_mode: bool = False
    ) -> LLMResponse:
        key = self._key(messages, model, json_mode, self._variant)
        path = self._dir / key[:2] / f"{key}.json"
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return LLMResponse(data["text"], float(data["latency_s"]), cached=True)
            except (OSError, ValueError, KeyError):
                pass  # corrupt entry: fall through and recompute
        resp = await self._inner.complete(messages, model=model, json_mode=json_mode)
        if not resp.text:
            return LLMResponse(resp.text, resp.latency_s, cached=False)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(
                    {"text": resp.text, "latency_s": resp.latency_s},
                    f,
                    ensure_ascii=False,
                )
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        return LLMResponse(resp.text, resp.latency_s, cached=False)
