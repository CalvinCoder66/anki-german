from __future__ import annotations

import re

import ToJyutping


def _parse_tojyutping(result: str | None) -> list[tuple[str, str]]:
    if not result:
        return []
    return re.findall(r"(.)\(([a-z]+\d)\)", result)


def lookup_jyutping(hanzi: str, existing: str = "") -> tuple[str, bool]:
    if existing:
        return existing, False
    try:
        parsed = _parse_tojyutping(ToJyutping.get_jyutping(hanzi))
        if parsed:
            return parsed[0][1], False
    except Exception:
        pass
    return "", True
