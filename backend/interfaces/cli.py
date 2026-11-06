"""Command line: `python -m backend.interfaces.cli ask QUESTION`.

Exit codes: 0 answered, abstained, or partial. 1 error. 2 bad configuration
or bad input. 3 quota or provider stop. Messages go to stderr.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import sys

from backend.config import ConfigError, load_settings
from backend.deps import Deps
from backend.live import (
    LiveAnswer,
    LiveConfigError,
    LiveStop,
    answer_to_dict,
    ask,
    build_live_deps,
)
from backend.models import Status

EXIT_OK, EXIT_ERROR, EXIT_CONFIG, EXIT_STOP = 0, 1, 2, 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="backend.interfaces.cli",
        description=(
            "Answer a question with web search and checked claims. "
            "Live calls use the same daily LLM budget as benchmark runs "
            "on the same model."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("ask", help="Research one question.")
    p.add_argument("question", help="The question to research.")
    p.add_argument(
        "--depth",
        choices=["quick", "standard", "deep"],
        default="standard",
        help="How much work to do. Default: standard.",
    )
    p.add_argument("--json", action="store_true", help="Print the result as JSON.")
    return parser


def format_text(a: LiveAnswer) -> str:
    """The text output: status, answer, numbered claims, providers, calls."""
    d = answer_to_dict(a)
    sources = {s["id"]: s for s in d["sources"]}
    lines = [f"Status: {d['status']}"]
    if d.get("reason"):
        lines.append(f"Stopped early: {d['reason']}")
    lines += ["", d["answer"]]
    if d["claims"]:
        lines.append("")
    for i, c in enumerate(d["claims"], 1):
        refs = " ".join(
            f"{sources[s]['title']} {sources[s]['url']}".strip()
            for s in c["sources"]
            if s in sources
        )
        line = f"{i}. [{c['label']}] {c['text']}"
        lines.append(f"{line} — {refs}" if refs else line)
    lines += [
        "",
        f"Providers: {', '.join(d['provider_used']) or 'none'}",
        f"LLM calls: {d['llm_calls']}",
    ]
    return "\n".join(lines)


def _fail(message: str, code: int) -> int:
    print(message, file=sys.stderr)
    return code


async def _close(deps: Deps) -> None:
    """Close the LLM clients before the event loop ends."""
    close = getattr(deps.llm, "aclose", None)
    if close is not None:
        with contextlib.suppress(Exception):
            await close()


async def run(args: argparse.Namespace, deps: Deps | None = None) -> int:
    """Run the `ask` command and return the exit code."""
    if not args.question.strip():
        return _fail("question must not be empty", EXIT_CONFIG)
    own_deps: Deps | None = None
    try:
        if deps is None:
            # Build the deps here so that this function can close them.
            own_deps = deps = build_live_deps(load_settings())
        answer = await ask(args.question, args.depth, deps=deps)
    except (ConfigError, LiveConfigError) as e:
        return _fail(str(e), EXIT_CONFIG)
    except LiveStop as e:
        return _fail(str(e), EXIT_STOP)
    except Exception as e:  # noqa: BLE001 - no traceback for the user
        return _fail(f"Error: {type(e).__name__}", EXIT_ERROR)
    finally:
        if own_deps is not None:
            await _close(own_deps)
    if args.json:
        print(json.dumps(answer_to_dict(answer), ensure_ascii=False))
    else:
        print(format_text(answer))
    if answer.result.status is Status.ERROR:
        return _fail(f"Error: {answer.result.error or 'the run failed'}", EXIT_ERROR)
    return EXIT_OK


def main(argv: list[str], *, deps: Deps | None = None) -> int:
    args = build_parser().parse_args(argv)
    return asyncio.run(run(args, deps))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
