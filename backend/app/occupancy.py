"""
Table occupancy logic.

1. Hit test   - a person counts for a table when the bbox center is inside the
                ROI, or at least `min_overlap` of the bbox area overlaps the ROI.
2. Debounce   - a table becomes "Occupied" only after someone stays `dwell_sec`
                continuously (walk-throughs are ignored), and goes back to
                "Empty" only after it has been clear for `clear_sec` (anti-flicker).

Visual states: EMPTY -> CONFIRMING -> OCCUPIED -> CLEARING -> EMPTY
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional

from .zones import Box

EMPTY, OCCUPIED = "Empty", "Occupied"


def person_in_roi(bbox: Box, roi: Box, min_overlap: float) -> bool:
    bx1, by1, bx2, by2 = bbox
    rx1, ry1, rx2, ry2 = roi

    cx, cy = (bx1 + bx2) // 2, (by1 + by2) // 2
    if rx1 <= cx <= rx2 and ry1 <= cy <= ry2:
        return True

    ix1, iy1 = max(bx1, rx1), max(by1, ry1)
    ix2, iy2 = min(bx2, rx2), min(by2, ry2)
    if ix2 <= ix1 or iy2 <= iy1:
        return False
    person_area = max(1, (bx2 - bx1) * (by2 - by1))
    return (ix2 - ix1) * (iy2 - iy1) / person_area >= min_overlap


@dataclass
class TableState:
    status: str = EMPTY
    state: str = "EMPTY"
    dwell_sec: float = 0.0
    clearance_sec: float = 0.0
    presence_start: Optional[float] = None
    absence_start: Optional[float] = None

    def public(self) -> dict:
        data = asdict(self)
        data.pop("presence_start")
        data.pop("absence_start")
        data["dwell_sec"] = round(self.dwell_sec, 2)
        data["clearance_sec"] = round(self.clearance_sec, 2)
        return data


class OccupancyTracker:
    def __init__(self, table_ids: list[str], dwell_sec: float, clear_sec: float, dropout_sec: float):
        self.dwell_sec = dwell_sec
        self.clear_sec = clear_sec
        self.dropout_sec = dropout_sec
        self.tables = {tid: TableState() for tid in table_ids}

    def update(self, present: dict[str, bool], now: float) -> dict[str, TableState]:
        for tid, t in self.tables.items():
            if present.get(tid, False):
                self._on_present(t, now)
            else:
                self._on_absent(t, now)
        return {tid: TableState(**asdict(t)) for tid, t in self.tables.items()}

    def _on_present(self, t: TableState, now: float) -> None:
        t.absence_start = None
        t.clearance_sec = 0.0
        if t.presence_start is None:
            t.presence_start = now
        t.dwell_sec = now - t.presence_start

        if t.status == OCCUPIED or t.dwell_sec >= self.dwell_sec:
            t.status, t.state = OCCUPIED, "OCCUPIED"
        else:
            t.state = "CONFIRMING"

    def _on_absent(self, t: TableState, now: float) -> None:
        if t.absence_start is None:
            t.absence_start = now
        t.clearance_sec = now - t.absence_start

        if t.status == OCCUPIED:
            if t.clearance_sec >= self.clear_sec:
                t.status, t.state = EMPTY, "EMPTY"
                t.presence_start = None
                t.dwell_sec = 0.0
            else:
                t.state = "CLEARING"
        else:
            # Tolerate momentary detector dropouts before resetting the dwell timer
            if t.clearance_sec >= self.dropout_sec:
                t.presence_start = None
                t.dwell_sec = 0.0
            t.state = "EMPTY"
