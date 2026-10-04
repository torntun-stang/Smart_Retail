"""
Draws table ROIs, person boxes and the HUD banner onto CCTV frames (BGR colors).

The frame is downscaled to the stream size first and the overlay is drawn at that
size, which is much cheaper than drawing on the full-resolution frame.
"""

from __future__ import annotations

import cv2
import numpy as np

from .detector import Detection
from .occupancy import TableState
from .zones import Box, ZoneConfig

FONT = cv2.FONT_HERSHEY_SIMPLEX

# visual state -> (border, fill, badge text color, fill alpha)
STATE_STYLE = {
    "OCCUPIED": ((50, 50, 235), (40, 40, 220), (255, 255, 255), 0.22),    # crimson
    "CONFIRMING": ((0, 215, 255), (0, 200, 255), (15, 15, 15), 0.22),     # gold
    "CLEARING": ((30, 140, 255), (30, 130, 240), (255, 255, 255), 0.20),  # amber
    "EMPTY": ((0, 220, 100), (0, 200, 90), (255, 255, 255), 0.16),        # emerald
}
PERSON_COLOR = (0, 240, 255)


class _Pen:
    """Line widths and font sizes relative to an 800 px tall output frame."""

    def __init__(self, out_h: int):
        u = out_h / 800
        self.u = u
        self.line = max(1, round(2 * u))
        self.font = 0.42 * u
        self.text = 1

    def px(self, value: float) -> int:
        return max(1, round(value * self.u))


def _scale(box: Box, s: float) -> Box:
    return (round(box[0] * s), round(box[1] * s), round(box[2] * s), round(box[3] * s))


def _tint(frame: np.ndarray, box: Box, color: tuple[int, int, int], alpha: float) -> None:
    """Alpha-blend a solid color over one region in place."""
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3])
    if x2 <= x1 or y2 <= y1:
        return
    region = frame[y1:y2, x1:x2]
    cv2.addWeighted(np.full_like(region, color), alpha, region, 1.0 - alpha, 0, dst=region)


def _badge_text(name: str, t: TableState, dwell_sec: float, clear_sec: float) -> str:
    if t.state == "CONFIRMING":
        return f"{name}: CONFIRMING {t.dwell_sec:.1f}s / {dwell_sec:.1f}s"
    if t.state == "CLEARING":
        return f"{name}: CLEARING {t.clearance_sec:.1f}s / {clear_sec:.1f}s"
    return f"{name}: {t.state}"


def _draw_table(frame, pen: _Pen, name: str, roi: Box, t: TableState, dwell_sec: float, clear_sec: float) -> None:
    x1, y1, x2, y2 = roi
    border, fill, text_color, alpha = STATE_STYLE.get(t.state, STATE_STYLE["EMPTY"])

    _tint(frame, roi, fill, alpha)
    cv2.rectangle(frame, (x1, y1), (x2, y2), border, pen.line)

    text = _badge_text(name, t, dwell_sec, clear_sec)
    (tw, th), _ = cv2.getTextSize(text, FONT, pen.font, pen.text)
    pad = pen.px(5)
    badge_w, badge_h = tw + 2 * pad, th + 2 * pad
    badge_x0 = max(0, min(x1, frame.shape[1] - badge_w))  # keep inside the frame
    badge_y1 = max(badge_h + pen.px(32), y1)  # keep clear of the HUD banner
    cv2.rectangle(frame, (badge_x0, badge_y1 - badge_h), (badge_x0 + badge_w, badge_y1), border, -1)
    cv2.putText(frame, text, (badge_x0 + pad, badge_y1 - pad), FONT, pen.font, text_color, pen.text, cv2.LINE_AA)

    # Progress bar while confirming (fills up) or clearing (drains)
    if t.state in ("CONFIRMING", "CLEARING"):
        if t.state == "CONFIRMING":
            progress, color = t.dwell_sec / dwell_sec, (0, 255, 255)
        else:
            progress, color = 1.0 - t.clearance_sec / clear_sec, (30, 140, 255)
        progress = min(1.0, max(0.0, progress))
        bar_h = pen.px(3)
        cv2.rectangle(frame, (badge_x0, badge_y1), (badge_x0 + badge_w, badge_y1 + bar_h), (35, 35, 35), -1)
        cv2.rectangle(frame, (badge_x0, badge_y1), (badge_x0 + int(badge_w * progress), badge_y1 + bar_h), color, -1)


def _draw_person(frame, pen: _Pen, bbox: Box, conf: float) -> None:
    x1, y1, x2, y2 = bbox
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    cv2.rectangle(frame, (x1, y1), (x2, y2), PERSON_COLOR, pen.line)

    label = f"Person {conf:.2f}"
    (lw, lh), _ = cv2.getTextSize(label, FONT, pen.font * 0.9, pen.text)
    pad = pen.px(4)
    cv2.rectangle(frame, (x1, y1 - lh - 2 * pad), (x1 + lw + 2 * pad, y1), PERSON_COLOR, -1)
    cv2.putText(frame, label, (x1 + pad, y1 - pad), FONT, pen.font * 0.9, (10, 10, 10), pen.text, cv2.LINE_AA)

    cv2.circle(frame, (cx, cy), pen.px(4), (0, 255, 255), -1)
    cv2.circle(frame, (cx, cy), pen.px(5), (0, 0, 0), 1)


def _draw_hud(frame, pen: _Pen, left: str, right: str) -> None:
    w = frame.shape[1]
    margin = pen.px(10)
    font = pen.font * 1.1
    (lw, _), _ = cv2.getTextSize(left, FONT, font, pen.text)
    (rw, _), _ = cv2.getTextSize(right, FONT, font, pen.text)
    if lw + rw + 3 * margin > w:  # shrink to fit narrow (portrait) frames
        font *= (w - 3 * margin) / (lw + rw)
        rw = cv2.getTextSize(right, FONT, font, pen.text)[0][0]

    bar_h = pen.px(30)
    _tint(frame, (0, 0, w, bar_h), (18, 20, 24), 0.78)
    baseline = bar_h // 2 + pen.px(5)
    cv2.putText(frame, left, (margin, baseline), FONT, font, (0, 230, 255), pen.text, cv2.LINE_AA)
    cv2.putText(frame, right, (w - rw - margin, baseline), FONT, font, (100, 255, 100), pen.text, cv2.LINE_AA)


def annotate_frame(
    frame: np.ndarray,
    zone: ZoneConfig,
    rois: dict[str, Box],
    tables: dict[str, TableState],
    detections: list[Detection],
    *,
    max_height: int,
    source_name: str,
    fps: float,
    hvac_reduction_pct: int,
    dwell_sec: float,
    clear_sec: float,
) -> np.ndarray:
    """Return a stream-sized copy of `frame` with the overlay drawn. `rois`/`detections` are in frame pixels."""
    h, w = frame.shape[:2]
    s = min(1.0, max_height / h)
    out = cv2.resize(frame, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else frame.copy()
    pen = _Pen(out.shape[0])

    for table in zone.tables:
        state = tables.get(table.id) or TableState()
        _draw_table(out, pen, table.name, _scale(rois[table.id], s), state, dwell_sec, clear_sec)

    for det in detections:
        _draw_person(out, pen, _scale(det.bbox, s), det.conf)

    occupied = sum(1 for t in tables.values() if t.status == "Occupied")
    _draw_hud(
        out, pen,
        f"{source_name} | FPS: {fps:.1f} | OCCUPANCY: {occupied}/{len(zone.tables)}",
        f"HVAC SAVING: -{hvac_reduction_pct}%",
    )
    return out
