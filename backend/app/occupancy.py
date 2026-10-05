"""
Table occupancy logic.

1. Assignment - every detected person counts for at most one table: the one whose
                ROI contains the person's "seat point" (horizontal center, 60% down
                the box, roughly the hips of a seated person). When ROIs overlap
                (tables seen at an angle), the smallest ROI wins, so one person is
                never counted at two tables.
2. Debounce   - a table becomes "Occupied" only after someone stays `dwell_sec`
                continuously (walk-throughs are ignored), and goes back to
                "Empty" only after it has been clear for `clear_sec` (anti-flicker).
3. Seats      - the number of people at a table is the median of the last few
                samples, so free seats = seats - people (while occupied). A box that
                lies mostly inside a bigger box (e.g. a second, head-only detection
                of the same person) is dropped first so one person is not counted twice.

Visual states: EMPTY -> CONFIRMING -> OCCUPIED -> CLEARING -> EMPTY
"""

from __future__ import annotations

import statistics
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Optional

from .zones import Box

EMPTY, OCCUPIED = "Empty", "Occupied"
SEAT_POINT_Y = 0.6        # fraction of the box height, from the top
PEOPLE_SAMPLES = 5        # median window for the per-table people count
DUPLICATE_INSIDE = 0.7    # drop a box when this fraction of it lies inside a bigger box


def seat_point(bbox: Box) -> tuple[float, float]:
    x1, y1, x2, y2 = bbox
    return (x1 + x2) / 2, y1 + SEAT_POINT_Y * (y2 - y1)


def _area(box: Box) -> int:
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def drop_duplicates(bboxes: list[Box]) -> list[Box]:
    """Remove boxes that mostly lie inside a larger box (duplicate detections of one person)."""
    kept: list[Box] = []
    for box in sorted(bboxes, key=_area, reverse=True):
        inside = any(
            _area((max(box[0], k[0]), max(box[1], k[1]), min(box[2], k[2]), min(box[3], k[3])))
            >= DUPLICATE_INSIDE * max(1, _area(box))
            for k in kept
        )
        if not inside:
            kept.append(box)
    return kept


def assign_people(bboxes: list[Box], rois: dict[str, Box]) -> dict[str, int]:
    """Number of people at each table; each person goes to at most one table."""
    counts = {tid: 0 for tid in rois}
    bboxes = drop_duplicates(bboxes)
    by_area = sorted(rois.items(), key=lambda item: (item[1][2] - item[1][0]) * (item[1][3] - item[1][1]))
    for bbox in bboxes:
        px, py = seat_point(bbox)
        for tid, (x1, y1, x2, y2) in by_area:
            if x1 <= px <= x2 and y1 <= py <= y2:
                counts[tid] += 1
                break
    return counts


@dataclass
class TableState:
    status: str = EMPTY
    state: str = "EMPTY"
    dwell_sec: float = 0.0
    clearance_sec: float = 0.0
    people: int = 0               # smoothed number of people at the table right now
    presence_start: Optional[float] = None
    absence_start: Optional[float] = None
    samples: deque = field(default_factory=lambda: deque(maxlen=PEOPLE_SAMPLES), repr=False)

    def seats_taken(self, seats: Optional[int]) -> int:
        """Seats counted as taken: only once the table is confirmed occupied."""
        if self.status != OCCUPIED:
            return 0
        taken = max(1, self.people)
        return min(seats, taken) if seats else taken

    def public(self, seats: Optional[int] = None) -> dict:
        taken = self.seats_taken(seats)
        return {
            "status": self.status,
            "state": self.state,
            "dwell_sec": round(self.dwell_sec, 2),
            "clearance_sec": round(self.clearance_sec, 2),
            "people": self.people,
            "seats_taken": taken,
            "free_seats": (seats - taken) if seats else None,
        }

    def copy(self) -> "TableState":
        data = asdict(self)
        data["samples"] = deque(self.samples, maxlen=PEOPLE_SAMPLES)
        return TableState(**data)


class OccupancyTracker:
    def __init__(self, table_ids: list[str], dwell_sec: float, clear_sec: float, dropout_sec: float):
        self.dwell_sec = dwell_sec
        self.clear_sec = clear_sec
        self.dropout_sec = dropout_sec
        self.tables = {tid: TableState() for tid in table_ids}

    def update(self, people: dict[str, int], now: float) -> dict[str, TableState]:
        for tid, t in self.tables.items():
            count = people.get(tid, 0)
            t.samples.append(count)
            t.people = round(statistics.median(t.samples))
            if count > 0:
                self._on_present(t, now)
            else:
                self._on_absent(t, now)
        return {tid: t.copy() for tid, t in self.tables.items()}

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
