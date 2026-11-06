"""MCP server over stdio with the `research` and `verify_claim` tools.

Stdout is the protocol channel: this module never prints to stdout.
A tool never raises to the client. It returns {"status": "error", ...}.
An unexpected error gives only the exception type name, because the
exception text could hold provider text.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from mcp.server.mcpserver import Context, MCPServer

from backend.agent.runner import AgentEvent
from backend.agent.steps import verify_claims
from backend.config import ConfigError, load_settings
from backend.deps import Deps
from backend.live import (
    BAD_FORMAT_MESSAGE,
    CONFIG_MESSAGE,
    DEPTHS,
    PROVIDER_MESSAGE,
    QUOTA_MESSAGE,
    LiveConfigError,
    LiveStop,
    answer_to_dict,
    ask,
    build_live_deps,
)
from backend.llm.budget import BudgetExceeded
from backend.llm.jsonutil import LLMFormatError
from backend.llm.retry import ProviderConfigError, RetryableError
from backend.models import Claim, Passage, passage_id

INTERNAL_ERROR = "internal error"


def _error(message: str) -> dict[str, Any]:
    return {"status": "error", "error": message}


def _unexpected(e: Exception) -> dict[str, Any]:
    return _error(f"{INTERNAL_ERROR}: {type(e).__name__}")


def build_server(deps_factory: Callable[[], Deps] | None = None) -> MCPServer:
    """Make the server. Without a factory, live deps are built on first use."""
    factory = deps_factory or (lambda: build_live_deps(load_settings()))
    cache: list[Deps] = []

    def get_deps() -> Deps:
        if not cache:
            cache.append(factory())
        return cache[0]

    # One run at a time: the deps share one retriever and its provider trace.
    # This also keeps the free-tier rate limits.
    lock = asyncio.Lock()
    server = MCPServer("research")

    @server.tool()
    async def research(
        question: str, depth: str = "standard", ctx: Context | None = None
    ) -> dict[str, Any]:
        """Answer a question with web search. Each claim is checked
        against its sources. Depth is quick, standard or deep."""
        try:
            if not question.strip():
                return _error("question must not be empty")
            if depth not in DEPTHS:
                return _error("depth must be quick, standard or deep")
            count = 0

            async def on_event(event: AgentEvent) -> None:
                nonlocal count
                count += 1
                if ctx is not None:
                    await ctx.report_progress(count, None, event.step)

            async with lock:
                answer = await ask(question, depth, deps=get_deps(), on_event=on_event)
            return answer_to_dict(answer)
        except (LiveStop, LiveConfigError, ConfigError) as e:
            return _error(str(e))
        except Exception as e:  # noqa: BLE001 - a tool must not raise
            return _unexpected(e)

    @server.tool()
    async def verify_claim(claim: str, passage: str) -> dict[str, Any]:
        """Check one claim against one passage of text. The label is
        supported, not_supported or contradicted."""
        try:
            if not claim.strip():
                return _error("claim must not be empty")
            if not passage.strip():
                return _error("passage must not be empty")
            title = "user passage"
            p = Passage(passage_id(title, passage), passage, "", title)
            async with lock:
                deps = get_deps()
                checked = await verify_claims(
                    [Claim(claim, [p.id])],
                    {p.id: p},
                    deps,
                    model=deps.settings.agent_model,
                )
            c = checked[0]
            label = c.label.value if c.label is not None else "not_supported"
            return {"label": label, "rationale": c.rationale}
        except (LiveStop, LiveConfigError, ConfigError) as e:
            return _error(str(e))
        except LLMFormatError:
            return _error(BAD_FORMAT_MESSAGE)
        except BudgetExceeded:
            return _error(QUOTA_MESSAGE)
        except RetryableError:
            return _error(PROVIDER_MESSAGE)
        except ProviderConfigError:
            return _error(CONFIG_MESSAGE)
        except Exception as e:  # noqa: BLE001 - a tool must not raise
            return _unexpected(e)

    return server


def main() -> None:
    build_server().run("stdio")


if __name__ == "__main__":
    main()
