"""JSON-returning completion helper with one retry."""

from __future__ import annotations

import json
import re

from backend.llm.base import LLMClient


class LLMFormatError(Exception):
    """The model did not return the requested JSON object."""


_FENCE = re.compile(r"^```[a-zA-Z0-9]*\s*\n?(.*?)\n?```\s*$", re.DOTALL)


def _parse(text: str, required_keys: set[str] | None) -> dict:
    s = text.strip()
    m = _FENCE.match(s)
    if m:
        s = m.group(1).strip()
    try:
        obj = json.loads(s)
    except ValueError as e:
        raise ValueError(f"Your reply was not valid JSON: {e}") from e
    if not isinstance(obj, dict):
        raise TypeError(
            "Your reply was not valid JSON object: expected a top-level object"
        )
    missing = sorted(required_keys - obj.keys()) if required_keys else []
    if missing:
        raise ValueError(
            f"Your reply was not valid JSON for this task: missing keys {missing}"
        )
    return obj


async def complete_json(
    llm: LLMClient,
    messages: list[dict],
    *,
    model: str,
    required_keys: set[str] | None = None,
) -> dict:
    resp = await llm.complete(messages, model=model, json_mode=True)
    try:
        return _parse(resp.text, required_keys)
    except (ValueError, TypeError) as first:
        retry = [
            *messages,
            {"role": "assistant", "content": resp.text},
            {
                "role": "user",
                "content": f"{first}. Reply again with only a valid JSON object.",
            },
        ]
    resp2 = await llm.complete(retry, model=model, json_mode=True)
    try:
        return _parse(resp2.text, required_keys)
    except (ValueError, TypeError) as second:
        raise LLMFormatError(str(second)) from second
