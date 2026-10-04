"""
Occupancy density over time, averaged into fixed time buckets for the dashboard chart.

Kept in memory only, so it resets when the server restarts.
"""

from __future__ import annotations

import threading
import time
from typing import Optional


class DensityHistory:
    def __init__(self, bucket_sec: int, max_buckets: int):
        self.bucket_sec = max(1, bucket_sec)
        self.max_buckets = max(1, max_buckets)
        self._buckets: dict[int, tuple[float, int]] = {}
        self._lock = threading.Lock()

    def _bucket_start(self, ts: float) -> int:
        # Align buckets to local wall-clock time (e.g. hourly buckets start at :00 local)
        offset = time.localtime(ts).tm_gmtoff
        return int((ts + offset) // self.bucket_sec * self.bucket_sec - offset)

    def add(self, occupancy_pct: float, ts: float) -> None:
        key = self._bucket_start(ts)
        oldest = key - (self.max_buckets - 1) * self.bucket_sec
        with self._lock:
            total, count = self._buckets.get(key, (0.0, 0))
            self._buckets[key] = (total + occupancy_pct, count + 1)
            for k in [k for k in self._buckets if k < oldest]:
                del self._buckets[k]

    def snapshot(self, now: Optional[float] = None) -> dict:
        """The last `max_buckets` buckets ending with the current one; empty buckets are null."""
        current = self._bucket_start(time.time() if now is None else now)
        starts = [current - i * self.bucket_sec for i in range(self.max_buckets - 1, -1, -1)]
        with self._lock:
            buckets = dict(self._buckets)
        points = []
        for start in starts:
            total, count = buckets.get(start, (0.0, 0))
            points.append({
                "start": start,
                "occupancy_pct": round(total / count, 1) if count else None,
            })
        return {"bucket_sec": self.bucket_sec, "points": points}
