"""Small shared helpers for doctor checks."""

from __future__ import annotations

import time


def timeout_for(deadline: float, cap: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return 0.1
    return max(0.1, min(cap, remaining))
