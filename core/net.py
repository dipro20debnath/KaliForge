"""Minimal HTTP helper built on urllib so KaliForge has no hard 'requests'
dependency. Honours the environment proxy and a custom CA bundle when one is
configured (``SSL_CERT_FILE`` / ``REQUESTS_CA_BUNDLE``), and always applies a
timeout."""
from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.request
from pathlib import Path

USER_AGENT = "KaliForge/1.0 (+security-dashboard)"
_CA_ENV_VARS = ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE")


def _ca_candidates() -> list[str]:
    """CA bundles the user configured, read at call time so a change to the
    environment is honoured without restarting."""
    return [os.environ.get(name, "") for name in _CA_ENV_VARS]


def _ssl_context() -> ssl.SSLContext:
    for candidate in _ca_candidates():
        if not candidate:
            continue
        try:
            # is_file() can raise PermissionError (e.g. a path under /root seen
            # by a normal user); an unreadable bundle must never break HTTPS.
            if not Path(candidate).is_file():
                continue
            return ssl.create_default_context(cafile=candidate)
        except (ssl.SSLError, OSError):
            continue
    return ssl.create_default_context()


class HttpError(Exception):
    pass


def get(url: str, timeout: float = 20.0, headers: dict | None = None) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=_ssl_context()) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        raise HttpError(f"HTTP {exc.code} for {url}") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise HttpError(f"request failed: {exc}") from exc


def get_json(url: str, timeout: float = 20.0, headers: dict | None = None) -> dict:
    raw = get(url, timeout=timeout, headers=headers)
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except ValueError as exc:
        raise HttpError(f"invalid JSON from {url}") from exc


def get_text(url: str, timeout: float = 20.0, headers: dict | None = None) -> str:
    return get(url, timeout=timeout, headers=headers).decode("utf-8", "replace")
