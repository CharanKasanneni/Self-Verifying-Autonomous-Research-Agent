"""Fetch a web page and return its main text.

The fetcher is safe to point at URLs that it does not control. It sends no
request to a private address. It checks every redirect. It obeys robots.txt.
It limits the size of a page and the rate for each host.

Known limit: the host name is resolved twice, once for the check and once by
httpx at connect time. After each reply, the fetcher checks the address of
the real peer and drops the reply if it is not public. The request itself
has then already reached that address. A full fix must connect to the
checked address.
"""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import socket
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

USER_AGENT = "research-agent/0.1 (+local research demo)"
MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
_TIMEOUT_S = 10.0
_RESOLVE_TIMEOUT_S = 5.0
_TEXT_TYPES = ("text/html", "text/plain")
_DROP_TAGS = ("script", "style", "nav", "header", "footer", "aside")

Resolver = Callable[[str], Awaitable[list[str]]]


def user_agent(contact: str = "") -> str:
    """The user agent. Wikipedia refuses requests without contact details."""
    if not contact:
        return USER_AGENT
    return f"research-agent/0.1 (local research demo; {contact})"


def is_public_address(ip: str) -> bool:
    """Return True only for an address on the public internet."""
    try:
        addr = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    if (
        addr.is_loopback
        or addr.is_private
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    ):
        return False
    return addr.is_global


async def _system_resolve(host: str) -> list[str]:
    infos = await asyncio.to_thread(socket.getaddrinfo, host, None)
    return [str(info[4][0]) for info in infos]


def _peer_is_public(resp: httpx.Response) -> bool:
    """Check the address of the real peer, when the transport tells it."""
    stream = resp.extensions.get("network_stream")
    if stream is None:
        return True
    try:
        addr = stream.get_extra_info("server_addr")
    except Exception:  # noqa: BLE001 - no peer info means no check
        return True
    if not addr:
        return True
    return is_public_address(str(addr[0]))


def _html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_DROP_TAGS):
        tag.decompose()
    return " ".join(soup.get_text(" ").split())


class _Budget:
    """Network time that is left for one call. Waits for the gate do not count."""

    def __init__(self, seconds: float) -> None:
        self.left = seconds


class PageFetcher:
    """Fetch pages with address, robots, size, and rate guards."""

    def __init__(
        self,
        cache_dir: Path,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        resolve: Resolver | None = None,
        min_interval_s: float = 1.0,
        total_timeout_s: float = 10.0,
        user_agent: str = USER_AGENT,
    ) -> None:
        self._cache_dir = Path(cache_dir)
        self._user_agent = user_agent
        self._transport = transport
        self._resolve = resolve or _system_resolve
        self._min_interval_s = min_interval_s
        self._total_timeout_s = total_timeout_s
        self._locks: dict[str, asyncio.Lock] = {}
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | None] = {}
        self._robots_locks: dict[str, asyncio.Lock] = {}

    async def fetch_text(self, url: str) -> str | None:
        """Return the main text of a page, or None on any failure.

        This method does not raise.
        """
        try:
            cached = self._read_cache(url)
            if cached is not None:
                return cached.get("text")
            if not await self._allowed_url(url):
                return None
            # One network time limit for all hops and for the body.
            text = await self._fetch(url, _Budget(self._total_timeout_s))
            # Only a good page is saved. A failure can be short-lived.
            if text is not None:
                self._write_cache(url, text)
            return text
        except Exception:  # noqa: BLE001 - this method must not raise
            return None

    # --- cache -----------------------------------------------------------

    def _cache_path(self, url: str) -> Path:
        return self._cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".json")

    def _read_cache(self, url: str) -> dict | None:
        try:
            data = json.loads(self._cache_path(url).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        text = data.get("text")
        # A record without good text is a cache miss.
        return data if isinstance(text, str) and text else None

    def _write_cache(self, url: str, text: str) -> None:
        record = {"text": text}
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            self._cache_path(url).write_text(json.dumps(record), encoding="utf-8")
        except OSError:
            pass

    # --- guards ----------------------------------------------------------

    async def _allowed_url(self, url: str) -> bool:
        """Check the scheme and that the host resolves to public addresses only."""
        parts = urlsplit(url)
        host = parts.hostname
        if parts.scheme not in ("http", "https") or not host:
            return False
        if "@" in parts.netloc:
            # No user name or password in a URL.
            return False
        try:
            ipaddress.ip_address(host)
        except ValueError:
            try:
                async with asyncio.timeout(_RESOLVE_TIMEOUT_S):
                    addresses = await self._resolve(host)
            except TimeoutError:
                # A host that does not resolve in time is not allowed.
                return False
        else:
            addresses = [host]
        return bool(addresses) and all(is_public_address(a) for a in addresses)

    async def _wait_turn(self, host: str) -> None:
        """Keep at least `min_interval_s` between two requests to one host."""
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            last = self._last_request.get(host)
            if last is not None:
                delay = last + self._min_interval_s - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)
            self._last_request[host] = time.monotonic()

    # --- requests --------------------------------------------------------

    async def _get(
        self,
        client: httpx.AsyncClient,
        url: str,
        *,
        text_only: bool,
        budget: _Budget,
        check_robots: bool = True,
    ) -> tuple[int, str] | None:
        """Get one URL and follow redirects by hand. Check each hop.

        Each hop must have a public address and must be allowed by the
        robots.txt of its own host.

        Return (status, body text), or None if a guard refuses the request.
        """
        for _ in range(MAX_REDIRECTS + 1):
            if not await self._allowed_url(url):
                return None
            if check_robots and not await self._robots_ok(client, url, budget):
                return None
            await self._wait_turn(urlsplit(url).hostname or "")
            start = time.monotonic()
            try:
                # The limit covers network time only, not the wait for the gate.
                async with asyncio.timeout(max(budget.left, 0)):
                    async with client.stream("GET", url) as resp:
                        if not _peer_is_public(resp):
                            return None
                        if resp.is_redirect:
                            url = urljoin(url, resp.headers["location"])
                            continue
                        ctype = resp.headers.get("content-type", "")
                        ctype = ctype.split(";")[0].strip().lower()
                        if resp.status_code != 200:
                            return resp.status_code, ""
                        if text_only and ctype not in _TEXT_TYPES:
                            return None
                        body = bytearray()
                        async for part in resp.aiter_bytes():
                            body.extend(part)
                            if len(body) > MAX_BYTES:
                                return None
                        text = bytes(body).decode(
                            resp.encoding or "utf-8", errors="replace"
                        )
                        if ctype == "text/html":
                            text = await asyncio.to_thread(_html_to_text, text)
                        return 200, text
            finally:
                budget.left -= time.monotonic() - start
        return None

    async def _robots_ok(
        self, client: httpx.AsyncClient, url: str, budget: _Budget
    ) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            # One download of robots.txt for each origin, also for parallel calls.
            lock = self._robots_locks.setdefault(origin, asyncio.Lock())
            async with lock:
                if origin not in self._robots:
                    self._robots[origin] = await self._load_robots(
                        client, origin, budget
                    )
        parser = self._robots[origin]
        return parser is None or parser.can_fetch(self._user_agent, url)

    async def _load_robots(
        self, client: httpx.AsyncClient, origin: str, budget: _Budget
    ) -> RobotFileParser | None:
        """Get the rules of one origin. None means that all paths are allowed."""
        try:
            got = await self._get(
                client,
                f"{origin}/robots.txt",
                text_only=False,
                budget=budget,
                check_robots=False,
            )
        except TimeoutError:
            raise
        except Exception:  # noqa: BLE001 - a bad robots.txt reply means no rules
            return None
        parser = RobotFileParser()
        if got is None:
            # A guard refused the request (RFC 9309: unreachable). No crawl.
            parser.disallow_all = True
            return parser
        if got[0] == 200:
            parser.parse(got[1].splitlines())
            return parser
        if got[0] >= 500:
            # RFC 9309: a server error means no crawl.
            parser.disallow_all = True
            return parser
        return None

    async def _fetch(self, url: str, budget: _Budget) -> str | None:
        async with httpx.AsyncClient(
            transport=self._transport,
            follow_redirects=False,
            timeout=_TIMEOUT_S,
            trust_env=False,
            headers={"User-Agent": self._user_agent},
        ) as client:
            got = await self._get(client, url, text_only=True, budget=budget)
        if got is None or got[0] != 200 or not got[1]:
            return None
        return got[1]
