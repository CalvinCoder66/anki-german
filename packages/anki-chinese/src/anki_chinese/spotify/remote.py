"""Commands sent to the add-on from this machine, so an agent can drive and inspect Spotify."""

from __future__ import annotations

import threading
import uuid
from collections import deque
from typing import Any

from anki_core.loopback import local_request

DEFAULT_PORT = 8791
_QUEUE_LIMIT = 20


def control_allowed(
    *, host: str | None, origin: str | None, content_type: str | None, port: int
) -> bool:
    """A browser always sends Origin on POST, so requiring none keeps web pages out."""
    return origin is None and local_request(
        method="POST", host=host, content_type=content_type, port=port
    )


class Remote:
    def __init__(self) -> None:
        self._lock = threading.Condition()
        self._queue: deque[dict[str, Any]] = deque()
        self._waiting: dict[str, tuple[threading.Event, list[Any]]] = {}

    def send(self, command: dict[str, Any], timeout: float = 15.0) -> Any:
        if not isinstance(command.get("action"), str):
            raise ValueError("send an action")
        command_id = uuid.uuid4().hex
        done = threading.Event()
        answer: list[Any] = []
        with self._lock:
            if len(self._queue) >= _QUEUE_LIMIT:
                raise ValueError("the add-on is not taking commands")
            self._waiting[command_id] = (done, answer)
            self._queue.append({**command, "id": command_id})
            self._lock.notify_all()
        try:
            if not done.wait(timeout):
                raise TimeoutError("the add-on did not answer; is Spotify open?")
            return answer[0]
        finally:
            with self._lock:
                self._waiting.pop(command_id, None)
                self._queue = deque(c for c in self._queue if c["id"] != command_id)

    def next(self, wait: float = 0.0) -> dict[str, Any] | None:
        """Held open until a command arrives: Chromium slows timers in a background window, not replies."""
        with self._lock:
            self._lock.wait_for(lambda: bool(self._queue), timeout=wait)
            return self._queue.popleft() if self._queue else None

    def answer(self, command_id: str, result: Any) -> None:
        with self._lock:
            waiting = self._waiting.get(command_id)
        if waiting:
            waiting[1].append(result)
            waiting[0].set()
