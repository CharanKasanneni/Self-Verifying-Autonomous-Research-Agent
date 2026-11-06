"""FastAPI app: live ask stream, scored runs, and the built web page.

An error message never holds key text, SEARCH_CONTACT text, or exception
text. The app logs no question text and no settings. For an internal error,
the log has only the exception type and the last traceback frames
(file:line:function).
"""

from __future__ import annotations

import asyncio
import logging
import mimetypes
import time
import traceback
from collections.abc import AsyncIterator, Callable
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from backend.agent.runner import AgentEvent
from backend.api.runs import get_run, list_runs
from backend.api.sse import format_event
from backend.config import ROOT, ConfigError, Settings, load_settings
from backend.deps import Deps
from backend.live import (
    DEPTHS,
    LiveConfigError,
    LiveStop,
    answer_to_dict,
    ask,
    build_live_deps,
)

MAX_QUESTION = 500
BUSY_MESSAGE = "One question at a time. Please wait."
READ_ONLY_MESSAGE = "Read-only mode: asking is turned off."
BAD_INPUT_MESSAGE = (
    f"The question must have 1 to {MAX_QUESTION} characters, "
    "and depth must be quick, standard or deep."
)
TOO_LARGE_MESSAGE = "The request is too large."
DEFAULT_HOSTS = ["127.0.0.1", "localhost"]
MAX_ASK_BYTES = 8192
STREAM_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
# The page needs these types. On Windows, the registry can change them.
WEB_TYPES = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}

logger = logging.getLogger("backend.api")


def _set_web_types() -> None:
    """Set the MIME types of the page files. The registry does not win."""
    for suffix, media_type in WEB_TYPES.items():
        mimetypes.add_type(media_type, suffix)


_set_web_types()


class AskBody(BaseModel):
    question: str
    depth: str = "standard"

    @field_validator("question")
    @classmethod
    def _question(cls, value: str) -> str:
        value = value.strip()
        if not 1 <= len(value) <= MAX_QUESTION:
            raise ValueError(f"question must have 1 to {MAX_QUESTION} characters")
        return value

    @field_validator("depth")
    @classmethod
    def _depth(cls, value: str) -> str:
        if value not in DEPTHS:
            raise ValueError("depth must be quick, standard or deep")
        return value


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


class AgentStreamingResponse(StreamingResponse):
    """A stream that cancels the agent task when the response ends.

    The generator may never start when the client leaves early. This
    class cancels the task in all cases.
    """

    def __init__(self, *args: Any, task: asyncio.Task, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._task = task

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._task.cancel()


class AskSizeLimit:
    """Refuse a POST to /api/ask with a body over MAX_ASK_BYTES.

    The check uses the content-length header. The body is not read.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope["method"] == "POST"
            and scope["path"] == "/api/ask"
        ):
            length = dict(scope["headers"]).get(b"content-length")
            if length is not None:
                try:
                    too_large = int(length) > MAX_ASK_BYTES
                except ValueError:
                    too_large = True
                if too_large:
                    response = _error(413, TOO_LARGE_MESSAGE)
                    await response(scope, receive, send)
                    return
        await self.app(scope, receive, send)


def _log_internal_error(e: BaseException) -> None:
    """Log the type and the last 3 frames. Never the exception text."""
    frames = traceback.extract_tb(e.__traceback__)[-3:]
    where = ", ".join(f"{f.filename}:{f.lineno}:{f.name}" for f in frames)
    logger.error("ask failed: %s at %s", type(e).__name__, where)


def _is_plain_path(path: str) -> bool:
    """True if `path` is a relative web path with no drive or share part."""
    if "\\" in path or ":" in path or "\x00" in path or path.startswith("/"):
        return False
    return not (PurePosixPath(path).is_absolute() or PureWindowsPath(path).anchor)


def create_app(
    deps_factory: Callable[[], Deps] | None = None,
    *,
    settings: Settings | None = None,
    runs_dir: Path | None = None,
    static_dir: Path | None = None,
    allowed_hosts: list[str] | None = None,
) -> FastAPI:
    """Make the app. Settings and live deps are made on first use."""
    _set_web_types()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    # The last middleware added runs first. The host check stays first.
    app.add_middleware(AskSizeLimit)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=list(DEFAULT_HOSTS if allowed_hosts is None else allowed_hosts),
    )
    runs_path = runs_dir if runs_dir is not None else ROOT / "runs"
    static_path = static_dir if static_dir is not None else ROOT / "frontend" / "dist"
    settings_cache: list[Settings] = [settings] if settings is not None else []
    deps_cache: list[Deps] = []
    # One run at a time: the deps share one retriever and its provider trace.
    lock = asyncio.Lock()

    @app.exception_handler(RequestValidationError)
    async def bad_input(request: Request, exc: RequestValidationError) -> JSONResponse:
        # The body does not echo the input.
        return _error(422, BAD_INPUT_MESSAGE)

    def get_settings() -> Settings:
        if not settings_cache:
            settings_cache.append(load_settings())
        return settings_cache[0]

    def get_deps() -> Deps:
        if not deps_cache:
            factory = deps_factory or (lambda: build_live_deps(get_settings()))
            deps_cache.append(factory())
        return deps_cache[0]

    async def run_agent(
        body: AskBody, queue: asyncio.Queue[tuple[str, dict[str, Any]]]
    ) -> None:
        """Run the agent and put the events on the queue. Release the lock."""
        started = time.monotonic()

        async def on_event(event: AgentEvent) -> None:
            data = {
                "step": event.step,
                "claims": len(event.claims),
                "passages": len(event.passages),
                "elapsed_s": round(time.monotonic() - started, 1),
            }
            queue.put_nowait(("step", data))

        try:
            answer = await ask(
                body.question, body.depth, deps=get_deps(), on_event=on_event
            )
            queue.put_nowait(("result", answer_to_dict(answer)))
        except (LiveStop, LiveConfigError, ConfigError) as e:
            queue.put_nowait(("error", {"error": str(e)}))
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 - the stream must end cleanly
            _log_internal_error(e)
            queue.put_nowait(
                ("error", {"error": f"Internal error: {type(e).__name__}"})
            )

    @app.post("/api/ask")
    async def ask_route(body: AskBody) -> Any:
        try:
            read_only = get_settings().read_only
        except ConfigError as e:
            return StreamingResponse(
                iter([format_event("error", {"error": str(e)})]),
                media_type="text/event-stream",
                headers=STREAM_HEADERS,
            )
        if read_only:
            return _error(403, READ_ONLY_MESSAGE)
        if lock.locked():
            return _error(429, BUSY_MESSAGE)
        await lock.acquire()
        queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()
        # The lock is released when the task ends, also when the task is
        # cancelled before it starts.
        task = asyncio.create_task(run_agent(body, queue))
        task.add_done_callback(lambda _: lock.release())

        async def stream() -> AsyncIterator[str]:
            try:
                while True:
                    name, data = await queue.get()
                    yield format_event(name, data)
                    if name != "step":
                        return
            finally:
                task.cancel()

        return AgentStreamingResponse(
            stream(),
            task=task,
            media_type="text/event-stream",
            headers=STREAM_HEADERS,
        )

    @app.api_route("/api/ask", methods=["GET", "PUT", "PATCH", "DELETE", "OPTIONS"])
    async def ask_wrong_method() -> JSONResponse:
        response = _error(405, "Method not allowed.")
        response.headers["Allow"] = "POST"
        return response

    @app.get("/api/config")
    async def config_route() -> Any:
        try:
            s = get_settings()
        except ConfigError as e:
            return _error(500, str(e))
        return {"read_only": s.read_only, "search_providers": list(s.search_providers)}

    @app.get("/api/runs")
    def runs_route() -> list[dict]:
        return list_runs(runs_path)

    @app.get("/api/runs/{run_id}")
    def run_route(run_id: str) -> Any:
        run = get_run(runs_path, run_id)
        if run is None:
            return _error(404, "Run not found.")
        return run

    @app.api_route(
        "/api/{rest:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    )
    async def api_unknown(rest: str) -> JSONResponse:
        return _error(404, "Not found.")

    index = static_path / "index.html"
    if static_path.is_dir() and index.is_file():
        base = static_path.resolve()

        @app.get("/{path:path}")
        async def spa(path: str) -> FileResponse:
            # A file inside the static folder is sent as it is. Other paths
            # get the page, and the page routes them. A path with a drive,
            # a share, a colon, or a backslash never reaches the disk.
            if path and _is_plain_path(path):
                try:
                    candidate = (base / path).resolve()
                    if candidate.is_relative_to(base) and candidate.is_file():
                        return FileResponse(candidate)
                except (OSError, ValueError):
                    pass
            return FileResponse(index)

    return app
