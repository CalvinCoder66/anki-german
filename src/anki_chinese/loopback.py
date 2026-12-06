"""Requests a local helper server accepts, whatever page it serves."""

from __future__ import annotations


def local_request(*, method: str, host: str | None, content_type: str | None, port: int) -> bool:
    """The Host check blocks DNS rebinding; requiring JSON on POST forces a browser to send a
    CORS preflight, which each server grants only to its own page."""
    if host not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
        return False
    return method != "POST" or (content_type or "").split(";")[0].strip() == "application/json"
