from __future__ import annotations


def local_request(*, method: str, host: str | None, content_type: str | None, port: int) -> bool:
    """Host check blocks DNS rebinding; JSON Content-Type forces a CORS preflight on POST."""
    if host not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
        return False
    return method != "POST" or (content_type or "").split(";")[0].strip() == "application/json"
