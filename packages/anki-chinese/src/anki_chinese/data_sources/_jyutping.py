from __future__ import annotations

import ToJyutping


def lookup_jyutping(hanzi: str, existing: str = "") -> tuple[str, bool]:
    if existing:
        return existing, False
    try:
        for _, reading in ToJyutping.get_jyutping_list(hanzi):
            if reading:
                return reading, False
    except Exception:
        pass
    return "", True
