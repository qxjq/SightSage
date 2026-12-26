from __future__ import annotations

import time


class Deadline:
    def __init__(self, budget_seconds: float) -> None:
        self._end = time.perf_counter() + max(0.1, float(budget_seconds))

    def remaining(self, reserve_seconds: float = 0.0) -> float:
        return max(0.0, self._end - time.perf_counter() - max(0.0, reserve_seconds))

    def expired(self, reserve_seconds: float = 0.0) -> bool:
        return self.remaining(reserve_seconds) <= 0.0

    def llm_timeout(self, *, reserve_seconds: float = 1.0, cap_seconds: float = 8.0, floor_seconds: float = 0.8) -> float | None:
        remaining = self.remaining(reserve_seconds)
        if remaining < floor_seconds:
            return None
        return max(floor_seconds, min(cap_seconds, remaining))
