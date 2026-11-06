"""Run the API server: python -m backend.api"""

from __future__ import annotations

import uvicorn

from backend.api.app import DEFAULT_HOSTS, create_app
from backend.config import load_settings


def main() -> None:
    settings = load_settings()
    # A wildcard bind address is not a host name that a client sends.
    hosts = list(DEFAULT_HOSTS)
    if settings.api_host not in ("0.0.0.0", "::", ""):
        hosts.append(settings.api_host)
    app = create_app(settings=settings, allowed_hosts=hosts)
    uvicorn.run(app, host=settings.api_host, port=settings.api_port)


if __name__ == "__main__":
    main()
