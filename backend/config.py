"""Settings loaded from environment variables / .env."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parent.parent


class ConfigError(Exception):
    """Raised when required configuration is missing or invalid."""


def apply_cache_env() -> None:
    """Point Hugging Face and pip caches inside the project folder."""
    os.environ.setdefault("HF_HOME", str(ROOT / "data" / "hf"))
    os.environ.setdefault("PIP_CACHE_DIR", str(ROOT / ".cache" / "pip"))


apply_cache_env()


@dataclass(frozen=True)
class Settings:
    llm_base_url: str
    # Keys are not in repr, so a debug print or a traceback cannot show them.
    llm_api_key: str = field(repr=False)
    agent_model: str
    judge_model: str
    # Judge provider. See load_settings for the rules when these are empty.
    judge_base_url: str = ""
    judge_api_key: str = field(default="", repr=False)
    cache_dir: Path = ROOT / "cache" / "llm"
    daily_call_budget: int | None = None
    rpm: int | None = None
    max_subqueries: int = 3
    max_gap_rounds: int = 2
    max_verify_loops: int = 2
    agentic_max_rounds: int = 3
    top_k: int = 5
    max_retries: int = 4
    min_supported_claims: int = 1
    min_supported_ratio: float = 0.5
    max_contradiction_passages: int = 12
    # Writer / gap-check evidence budget: agentic RAG's max of 3 rounds x top_k 5.
    max_write_passages: int = 15
    parallel_research: bool = True
    enable_verify: bool = True
    # Hidden reasoning level for gpt-oss models on Groq. None sends no value.
    reasoning_effort: str | None = None
    # Live search providers, in the order that they are tried.
    search_providers: tuple[str, ...] = ("wikipedia", "duckduckgo")
    # The key is not in repr, for the same reason as the LLM keys.
    tavily_api_key: str = field(default="", repr=False)
    # Time limit in seconds for one live research run.
    live_time_limit_s: int = 180
    # A URL or an email for the user agent of live search. Only Wikipedia gets
    # it. The page fetcher does not send it. It can be personal data, so
    # it is not in repr.
    search_contact: str = field(default="", repr=False)
    # Address and port of the web API.
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    # When true, the API refuses to start a new research run.
    read_only: bool = False


def _opt_int(env: Mapping[str, str], name: str) -> int | None:
    raw = env.get(name, "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError as e:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from e


_TRUE_WORDS = ("1", "true", "yes", "on")
_FALSE_WORDS = ("0", "false", "no", "off")


def _bool(env: Mapping[str, str], name: str) -> bool:
    raw = env.get(name, "").strip().lower()
    if not raw or raw in _FALSE_WORDS:
        return False
    if raw in _TRUE_WORDS:
        return True
    raise ConfigError(f"{name} must be true or false, got {raw!r}")


_REASONING_EFFORTS = ("low", "medium", "high")


def _reasoning_effort(env: Mapping[str, str]) -> str | None:
    raw = env.get("REASONING_EFFORT", "").strip()
    if not raw:
        return None
    if raw not in _REASONING_EFFORTS:
        raise ConfigError("REASONING_EFFORT must be low, medium or high")
    return raw


_SEARCH_PROVIDERS = ("duckduckgo", "tavily", "wikipedia")


def _search_providers(env: Mapping[str, str]) -> tuple[str, ...]:
    raw = env.get("SEARCH_PROVIDERS", "").strip()
    if not raw:
        return ("wikipedia", "duckduckgo")
    names = tuple(n.strip().lower() for n in raw.split(",") if n.strip())
    unknown = [n for n in names if n not in _SEARCH_PROVIDERS]
    if unknown or not names:
        raise ConfigError(
            f"SEARCH_PROVIDERS must use only: {', '.join(_SEARCH_PROVIDERS)}"
        )
    if len(set(names)) != len(names):
        raise ConfigError("SEARCH_PROVIDERS must not repeat a name")
    return names


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Build Settings from `env` (default: .env merged into os.environ)."""
    if env is None:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
        env = os.environ
    missing = [n for n in ("AGENT_MODEL", "JUDGE_MODEL") if not env.get(n, "").strip()]
    if missing:
        raise ConfigError(f"Missing required settings: {', '.join(missing)}")
    cache = env.get("CACHE_DIR", "").strip()
    base_url = env.get("LLM_BASE_URL", "").strip()
    api_key = env.get("LLM_API_KEY", "").strip()
    # Without a URL, the SDK sends the key to its default provider (OpenAI).
    if api_key and not base_url:
        raise ConfigError("LLM_BASE_URL is required when LLM_API_KEY is set")
    judge_url = env.get("JUDGE_BASE_URL", "").strip()
    judge_key = env.get("JUDGE_API_KEY", "").strip()
    if not judge_url:
        # Same provider as the agent: use its URL and key.
        judge_url, judge_key = base_url, api_key
    elif judge_url == base_url:
        judge_key = judge_key or api_key
    elif not judge_key:
        # Never send the agent key to another provider.
        raise ConfigError(
            "JUDGE_API_KEY is required when JUDGE_BASE_URL differs from LLM_BASE_URL"
        )
    # Same rule for the judge pair, after the fallback.
    if judge_key and not judge_url:
        raise ConfigError("JUDGE_BASE_URL is required when JUDGE_API_KEY is set")
    providers = _search_providers(env)
    tavily_key = env.get("TAVILY_API_KEY", "").strip()
    if "tavily" in providers and not tavily_key:
        raise ConfigError("TAVILY_API_KEY is required when SEARCH_PROVIDERS has tavily")
    live_limit = _opt_int(env, "LIVE_TIME_LIMIT_S")
    if live_limit is not None and live_limit < 1:
        raise ConfigError("LIVE_TIME_LIMIT_S must be 1 or more")
    contact = env.get("SEARCH_CONTACT", "").strip()
    # The value goes in an HTTP header: printable ASCII only.
    if any(not (" " <= ch <= "~") for ch in contact):
        raise ConfigError("SEARCH_CONTACT must use printable ASCII characters only")
    api_port = _opt_int(env, "API_PORT")
    if api_port is not None and not 1 <= api_port <= 65535:
        raise ConfigError("API_PORT must be from 1 to 65535")
    return Settings(
        llm_base_url=base_url,
        llm_api_key=api_key,
        agent_model=env["AGENT_MODEL"].strip(),
        judge_model=env["JUDGE_MODEL"].strip(),
        judge_base_url=judge_url,
        judge_api_key=judge_key,
        cache_dir=ROOT / cache if cache else ROOT / "cache" / "llm",
        daily_call_budget=_opt_int(env, "DAILY_CALL_BUDGET"),
        rpm=_opt_int(env, "LLM_RPM"),
        reasoning_effort=_reasoning_effort(env),
        search_providers=providers,
        tavily_api_key=tavily_key,
        live_time_limit_s=180 if live_limit is None else live_limit,
        search_contact=contact,
        api_host=env.get("API_HOST", "").strip() or "127.0.0.1",
        api_port=8000 if api_port is None else api_port,
        read_only=_bool(env, "READ_ONLY"),
    )


def judge_settings(s: Settings) -> Settings:
    """Return settings for the judge provider.

    The judge uses its own base URL and key, and its own cache and budget
    file, because it can be a different provider. It does not use the agent's
    reasoning effort, because that setting is for the agent provider.
    """
    return replace(
        s,
        llm_base_url=s.judge_base_url,
        llm_api_key=s.judge_api_key,
        cache_dir=s.cache_dir / "judge",
        reasoning_effort=None,
    )
