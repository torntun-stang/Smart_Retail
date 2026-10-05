"""
Zone / table configuration, one JSON file per camera (`config/zones/*.json`).

`source` is the camera for this zone: a video file (relative to backend/), a
stream URL or a webcam index. `roi` is [x1, y1, x2, y2] in the pixel space of
`frame_size` (the frame the ROIs were calibrated on) and is rescaled to the live
frame size at runtime. When `reference_image` is set, the ROIs follow camera
movement by matching each frame against that image (see align.py).
`map` is the tile placement on the dashboard seat map: [col, row, col_span, row_span]
inside a `map_grid` of [cols, rows].
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .config import resolve_path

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
    id: str
    site: str
    zone: str
    source: str
    frame_size: tuple[int, int]
    map_grid: Optional[tuple[int, int]]
    tables: list[Table]
    reference_image: Optional[Path] = None
    min_overlap: Optional[float] = None

    def scaled_rois(self, width: int, height: int) -> dict[str, Box]:
        """ROIs rescaled from the calibration frame to a live frame of `width` x `height`."""
        base_w, base_h = self.frame_size
        sx, sy = width / base_w, height / base_h
        return {
            t.id: (int(t.roi[0] * sx), int(t.roi[1] * sy), int(t.roi[2] * sx), int(t.roi[3] * sy))
            for t in self.tables
        }

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.site, "zone": self.zone, "map_grid": self.map_grid}


def _box(value) -> Box:
    if not value or len(value) != 4:
        raise ValueError(f"expected 4 integers, got {value!r}")
    return tuple(int(v) for v in value)  # type: ignore[return-value]


def _source(value) -> str:
    """A source may be a file path, a stream URL (rtsp://, http://) or a webcam index."""
    value = str(value).strip()
    if value.isdigit() or "://" in value:
        return value
    return str(resolve_path(value))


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

    if "source" not in data:
        raise ValueError(f"{path} has no \"source\" (video file, stream URL or webcam index)")

    grid = data.get("map_grid")
    reference = data.get("reference_image")
    return ZoneConfig(
        id=data.get("id", path.stem),
        site=data.get("site", "Smart Retail"),
        zone=data.get("zone", "Zone A"),
        source=_source(data["source"]),
        frame_size=tuple(int(v) for v in data.get("frame_size", (1080, 1920))),  # type: ignore[arg-type]
        map_grid=(int(grid[0]), int(grid[1])) if grid else None,
        tables=tables,
        reference_image=resolve_path(reference) if reference else None,
        min_overlap=float(data["min_overlap"]) if "min_overlap" in data else None,
    )
