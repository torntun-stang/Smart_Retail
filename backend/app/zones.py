"""
Zone / table configuration loaded from `config/table_rois.json`.

`roi` is [x1, y1, x2, y2] in the pixel space of `frame_size` (the frame the
ROIs were calibrated on) and is rescaled to the live frame size at runtime.
`map` is the tile placement on the dashboard seat map: [col, row, col_span, row_span]
inside a `map_grid` of [cols, rows].
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

Box = tuple[int, int, int, int]


@dataclass(frozen=True)
class Table:
    id: str
    name: str
    label: str
    seats: Optional[int]
    roi: Box
    map: Optional[Box]


@dataclass(frozen=True)
class ZoneConfig:
    site: str
    zone: str
    frame_size: tuple[int, int]
    map_grid: Optional[tuple[int, int]]
    tables: list[Table]

    def scaled_rois(self, width: int, height: int) -> dict[str, Box]:
        """ROIs rescaled from the calibration frame to a live frame of `width` x `height`."""
        base_w, base_h = self.frame_size
        sx, sy = width / base_w, height / base_h
        return {
            t.id: (int(t.roi[0] * sx), int(t.roi[1] * sy), int(t.roi[2] * sx), int(t.roi[3] * sy))
            for t in self.tables
        }

    def to_dict(self) -> dict:
        return {"name": self.site, "zone": self.zone, "map_grid": self.map_grid}


def _box(value) -> Box:
    if not value or len(value) != 4:
        raise ValueError(f"expected 4 integers, got {value!r}")
    return tuple(int(v) for v in value)  # type: ignore[return-value]


def load_zone_config(path: Path) -> ZoneConfig:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    tables = []
    for item in data["tables"]:
        tables.append(Table(
            id=item["id"],
            name=item.get("name", item["id"].replace("_", " ")),
            label=item.get("label") or item.get("name", item["id"]),
            seats=item.get("seats"),
            roi=_box(item["roi"]),
            map=_box(item["map"]) if item.get("map") else None,
        ))
    if not tables:
        raise ValueError(f"{path} defines no tables")

    grid = data.get("map_grid")
    return ZoneConfig(
        site=data.get("site", "Smart Retail"),
        zone=data.get("zone", "Zone A"),
        frame_size=tuple(int(v) for v in data.get("frame_size", (1080, 1920))),  # type: ignore[arg-type]
        map_grid=(int(grid[0]), int(grid[1])) if grid else None,
        tables=tables,
    )
