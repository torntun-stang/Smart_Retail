"""
ROI calibration helper.

Draws the table ROIs of one zone config (config/zones/*.json) on its reference
frame, and optionally lets you redraw them with the mouse. The reference frame is
the zone's `reference_image` when set (ROIs follow camera movement relative to
it), otherwise a frame grabbed from the zone's `source`.

Usage (from backend/, with the venv active):
  python tools/calibrate_rois.py --zone config/zones/zone_a.json         # export data/calibration/calibration_preview.jpg
  python tools/calibrate_rois.py --zone config/zones/zone_a.json --gui   # redraw: 1-9 select table, drag = box, s = save, q = quit
  python tools/calibrate_rois.py --zone config/zones/zone_b.json --at 12.5  # grab the frame at 12.5 s (no reference_image)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.config import resolve_path, settings  # noqa: E402
from app.zones import load_zone_config  # noqa: E402

OUT_DIR = BACKEND_DIR / "data" / "calibration"
FRAME_OUT = OUT_DIR / "calibration_frame.jpg"
PREVIEW_OUT = OUT_DIR / "calibration_preview.jpg"
COLORS = [(0, 230, 100), (0, 180, 255), (255, 120, 0), (200, 80, 255), (80, 200, 255), (255, 200, 0)]


def grab_frame(source: str, at_sec: float) -> np.ndarray:
    cap = cv2.VideoCapture(int(source) if source.isdigit() else source)
    if not cap.isOpened():
        raise SystemExit(f"Cannot open CCTV source: {source}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(at_sec * fps))
    ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        raise SystemExit("Failed to read a reference frame")
    return frame


def draw_rois(image: np.ndarray, names: list[str], rois: list[list[int]], selected: int | None = None) -> np.ndarray:
    out = image.copy()
    for i, (name, (x1, y1, x2, y2)) in enumerate(zip(names, rois)):
        color = COLORS[i % len(COLORS)]
        overlay = out.copy()
        cv2.rectangle(overlay, (x1, y1), (x2, y2), color, -1)
        cv2.addWeighted(overlay, 0.2, out, 0.8, 0, out)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 8 if i == selected else 4)

        label = f"{i + 1}. {name}: [{x1},{y1},{x2},{y2}]"
        (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
        top = max(lh + 14, y1)
        cv2.rectangle(out, (x1, top - lh - 14), (x1 + lw + 16, top), color, -1)
        cv2.putText(out, label, (x1 + 8, top - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
    return out


def save_config(path: Path, rois: list[list[int]], frame_size: tuple[int, int]) -> None:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    data["frame_size"] = list(frame_size)
    for table, roi in zip(data["tables"], rois):
        table["roi"] = roi
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"Saved ROIs to {path}")


def run_gui(frame: np.ndarray, names: list[str], rois: list[list[int]]) -> bool:
    """Returns True when the user pressed 's' to save."""
    h, w = frame.shape[:2]
    scale = min(1.0, 900.0 / h)
    selected = 0
    drag: dict = {"start": None, "end": None}

    def on_mouse(event, x, y, _flags, _param):
        pt = (int(x / scale), int(y / scale))
        if event == cv2.EVENT_LBUTTONDOWN:
            drag["start"] = drag["end"] = pt
        elif event == cv2.EVENT_MOUSEMOVE and drag["start"]:
            drag["end"] = pt
        elif event == cv2.EVENT_LBUTTONUP and drag["start"]:
            (x1, y1), (x2, y2) = drag["start"], pt
            drag["start"] = drag["end"] = None
            if abs(x2 - x1) > 20 and abs(y2 - y1) > 20:
                rois[selected] = [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]
                print(f"{names[selected]} -> {rois[selected]}")

    window = "ROI calibration (1-9 select, drag = draw, s = save, q = quit)"
    cv2.namedWindow(window, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(window, on_mouse)
    try:
        while True:
            canvas = draw_rois(frame, names, rois, selected)
            if drag["start"] and drag["end"]:
                cv2.rectangle(canvas, drag["start"], drag["end"], (0, 255, 255), 3)
            cv2.rectangle(canvas, (0, 0), (w, 60), (20, 20, 20), -1)
            cv2.putText(canvas, f"Editing {selected + 1}. {names[selected]}  |  1-9 select  drag = box  s = save  q = quit",
                        (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
            cv2.imshow(window, cv2.resize(canvas, (int(w * scale), int(h * scale))))

            key = cv2.waitKey(20) & 0xFF
            if ord("1") <= key <= ord("9") and key - ord("1") < len(names):
                selected = key - ord("1")
            elif key == ord("s"):
                return True
            elif key in (ord("q"), 27):
                print("Exited without saving.")
                return False
    finally:
        cv2.destroyAllWindows()


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibrate table ROIs for one camera zone")
    parser.add_argument("--zone", type=resolve_path, default=settings.zone_configs[0],
                        help="zone config JSON (default: first entry of ZONE_CONFIGS)")
    parser.add_argument("--at", type=float, default=0.5, help="frame time in seconds when the zone has no reference_image")
    parser.add_argument("--gui", action="store_true", help="redraw ROIs in an OpenCV window")
    args = parser.parse_args()

    zone = load_zone_config(args.zone)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if zone.reference_image:
        frame = cv2.imread(str(zone.reference_image))
        if frame is None:
            raise SystemExit(f"Cannot read reference image: {zone.reference_image}")
        print(f"Using reference image {zone.reference_image}")
    else:
        frame = grab_frame(zone.source, args.at)
        cv2.imwrite(str(FRAME_OUT), frame)
        print(f"Reference frame -> {FRAME_OUT}")
    h, w = frame.shape[:2]

    names = [t.name for t in zone.tables]
    scaled = zone.scaled_rois(w, h)
    rois = [list(scaled[t.id]) for t in zone.tables]

    if args.gui and run_gui(frame, names, rois):
        save_config(args.zone, rois, (w, h))

    cv2.imwrite(str(PREVIEW_OUT), draw_rois(frame, names, rois))
    print(f"Preview -> {PREVIEW_OUT}")
    for name, roi in zip(names, rois):
        print(f"  {name:<20} {roi}")


if __name__ == "__main__":
    main()
