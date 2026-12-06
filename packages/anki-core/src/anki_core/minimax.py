from __future__ import annotations

import contextlib
import json
import os
import time
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_API_HOST = "https://api.minimax.io"
DEFAULT_MODEL = "speech-2.8-turbo"
DEFAULT_MANDARIN_VOICE_ID = "Chinese (Mandarin)_Cute_Spirit"
_MAX_REQUESTS_PER_MINUTE = 60
_WINDOW_SECONDS = 60.0
_MAX_ATTEMPTS = 5
_RATE_LIMIT_DELAY_SECONDS = 15.0
_TIMEOUT_SECONDS = 30.0
_SAMPLE_RATE = 32000
_BITRATE = 128000


class TTSError(RuntimeError):
    pass


class TTSConfigurationError(TTSError):
    pass


class TTSRateLimitError(TTSError):
    pass


@dataclass(frozen=True)
class MiniMaxSettings:
    api_host: str = DEFAULT_API_HOST
    model: str = DEFAULT_MODEL
    mandarin_voice_id: str = DEFAULT_MANDARIN_VOICE_ID
    timeout_seconds: float = _TIMEOUT_SECONDS

    @classmethod
    def from_env(cls) -> MiniMaxSettings:
        return cls(
            api_host=_read_env("MINIMAX_API_HOST", DEFAULT_API_HOST).rstrip("/"),
            model=_read_env("MINIMAX_TTS_MODEL", DEFAULT_MODEL),
            mandarin_voice_id=_read_env("MINIMAX_MANDARIN_VOICE_ID", DEFAULT_MANDARIN_VOICE_ID),
        )

    @property
    def endpoint(self) -> str:
        return f"{self.api_host}/v1/t2a_v2"

    def profile_dict(self) -> dict[str, Any]:
        return {
            "provider": "minimax",
            "model": self.model,
            "voice": self.mandarin_voice_id,
            "language_code": "Chinese",
            "settings": {
                "api_host": self.api_host,
                "sample_rate": _SAMPLE_RATE,
                "bitrate": _BITRATE,
                "format": "mp3",
                "channel": 1,
                "speed": 1.0,
                "vol": 1.0,
                "pitch": 0,
            },
        }


def _read_env(name: str, default: str) -> str:
    return os.getenv(name, "").strip() or default


def _require_api_key() -> str:
    api_key = os.getenv("MINIMAX_API_KEY", "").strip()
    if not api_key:
        raise TTSConfigurationError("MINIMAX_API_KEY not set (docs/architecture.md#secrets).")
    return api_key


def _extract_status(payload: dict[str, Any]) -> tuple[int | None, str | None]:
    base_resp = payload.get("base_resp")
    if not isinstance(base_resp, dict):
        return None, None
    raw_code = base_resp.get("status_code")
    code: int | None = None
    if isinstance(raw_code, int):
        code = raw_code
    elif isinstance(raw_code, str) and raw_code.lstrip("-").isdigit():
        code = int(raw_code)
    raw_msg = base_resp.get("status_msg")
    msg = raw_msg.strip() if isinstance(raw_msg, str) else None
    return code, msg or None


def _is_rate_limited(message: str) -> bool:
    lowered = message.lower()
    return any(
        token in lowered for token in ("429", "rate limit", "too many requests", "quota", "rpm")
    )


def _http_error(error: HTTPError) -> TTSError:
    raw = error.read().decode("utf-8", errors="replace")
    message = raw.strip() or f"MiniMax HTTP {error.code}"
    with contextlib.suppress(json.JSONDecodeError):
        _, status_msg = _extract_status(json.loads(raw))
        if status_msg:
            message = status_msg
    if error.code in {401, 403}:
        return TTSConfigurationError(
            f"{message} Check MINIMAX_API_KEY and MINIMAX_API_HOST "
            "(global: https://api.minimax.io, mainland: https://api.minimaxi.com)."
        )
    if error.code == 429 or _is_rate_limited(message):
        return TTSRateLimitError(message)
    return TTSError(message)


def _build_payload(
    *,
    text: str,
    voice_id: str,
    language_boost: str,
    model: str,
    stream: bool = False,
) -> dict[str, object]:
    return {
        "model": model,
        "text": text,
        "stream": stream,
        "language_boost": language_boost,
        "output_format": "hex",
        "voice_setting": {"voice_id": voice_id, "speed": 1.0, "vol": 1.0, "pitch": 0},
        "audio_setting": {
            "sample_rate": _SAMPLE_RATE,
            "bitrate": _BITRATE,
            "format": "mp3",
            "channel": 1,
        },
    }


class MiniMaxClient:
    def __init__(
        self,
        *,
        settings: MiniMaxSettings | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        max_attempts: int = _MAX_ATTEMPTS,
    ) -> None:
        self.settings = settings or MiniMaxSettings.from_env()
        self._clock = clock
        self._sleep = sleep
        self._max_attempts = max_attempts
        self._timestamps: deque[float] = deque()

    def _acquire_slot(self) -> None:
        now = self._clock()
        while self._timestamps and now - self._timestamps[0] >= _WINDOW_SECONDS:
            self._timestamps.popleft()
        if len(self._timestamps) >= _MAX_REQUESTS_PER_MINUTE:
            wait = _WINDOW_SECONDS - (now - self._timestamps[0])
            if wait > 0:
                self._sleep(wait)
        self._timestamps.append(self._clock())

    def synthesize_to_file(
        self,
        *,
        text: str,
        output_path: Path,
        voice_id: str | None = None,
        language_boost: str = "Chinese",
        force: bool = False,
    ) -> Path:
        if not force and output_path.exists() and output_path.stat().st_size > 0:
            return output_path

        api_key = _require_api_key()
        payload = _build_payload(
            text=text,
            voice_id=voice_id or self.settings.mandarin_voice_id,
            language_boost=language_boost,
            model=self.settings.model,
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        last_error: Exception | None = None
        for attempt in range(1, self._max_attempts + 1):
            self._acquire_slot()
            try:
                audio_bytes = self._post_and_decode(api_key, payload)
                output_path.write_bytes(audio_bytes)
                return output_path
            except TTSConfigurationError:
                raise
            except TTSRateLimitError as error:
                last_error = error
                if attempt < self._max_attempts:
                    self._sleep(_RATE_LIMIT_DELAY_SECONDS)
            except TTSError as error:
                last_error = error
                if attempt < self._max_attempts:
                    self._sleep(min(2.0 * attempt, 10.0))
        if output_path.exists() and output_path.stat().st_size == 0:
            output_path.unlink()
        raise TTSError(
            f"MiniMax synthesis failed after {self._max_attempts} attempts: {last_error}"
        )

    def stream_plain_mandarin(self, text: str) -> Iterator[bytes]:
        """Yield MP3 chunks as MiniMax produces them; no retries so live chat never stalls."""
        api_key = _require_api_key()
        payload = _build_payload(
            text=text,
            voice_id=self.settings.mandarin_voice_id,
            language_boost="Chinese",
            model=self.settings.model,
            stream=True,
        )
        request = Request(
            self.settings.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        self._acquire_slot()
        try:
            with urlopen(request, timeout=self.settings.timeout_seconds) as response:
                other_lines: list[bytes] = []
                for raw in response:
                    line = raw.strip()
                    if not line.startswith(b"data:"):
                        other_lines.append(line)
                        continue
                    try:
                        event = json.loads(line[len(b"data:") :])
                    except ValueError:
                        continue
                    code, msg = _extract_status(event)
                    if code not in {None, 0}:
                        raise TTSError(msg or f"MiniMax status_code={code}")
                    data = event.get("data") or {}
                    # Final event (status 2) repeats the full clip; only status 1 is incremental.
                    if data.get("status") == 1 and data.get("audio"):
                        yield bytes.fromhex(data["audio"])
                    elif data.get("status") == 2:
                        return
                with contextlib.suppress(ValueError):
                    code, msg = _extract_status(json.loads(b"".join(other_lines) or b"{}"))
                    if code not in {None, 0}:
                        raise TTSError(msg or f"MiniMax status_code={code}")
                raise TTSError("MiniMax stream ended before the clip was complete")
        except HTTPError as error:
            raise _http_error(error) from error
        except URLError as error:
            raise TTSError(f"MiniMax request failed: {error.reason}") from error

    def _post_and_decode(self, api_key: str, payload: dict[str, object]) -> bytes:
        request = Request(
            self.settings.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.settings.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            raise _http_error(error) from error
        except URLError as error:
            raise TTSError(f"MiniMax request failed: {error.reason}") from error
        except json.JSONDecodeError as error:
            raise TTSError("MiniMax returned invalid JSON") from error

        code, msg = _extract_status(data)
        if code not in {None, 0}:
            message = msg or f"MiniMax status_code={code}"
            lowered = message.lower()
            if "invalid api key" in lowered or "unauthorized" in lowered or "voice id" in lowered:
                raise TTSConfigurationError(message)
            if _is_rate_limited(message):
                raise TTSRateLimitError(message)
            raise TTSError(message)

        audio_hex = (data.get("data") or {}).get("audio")
        if not isinstance(audio_hex, str) or not audio_hex:
            raise TTSError("MiniMax response did not include audio content")
        try:
            return bytes.fromhex(audio_hex)
        except ValueError as error:
            raise TTSError("MiniMax returned invalid hex audio") from error
