"""Server-sent events (SSE) formatting."""

from __future__ import annotations

import json
from typing import Any


def format_event(event: str, data: dict[str, Any]) -> str:
    """Return one SSE message. The JSON data is on one line."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
