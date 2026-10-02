"""
ROI Calibration Helper for Smart Space & Energy Optimizer
---------------------------------------------------------
Extracts a reference frame from Mock_cctv1, lets you verify or fine-tune
the [x1, y1, x2, y2] bounding boxes for the 3 tables, and exports them
to backend/table_rois.json for production use in main.py.

Usage:
  python calibrate_rois.py                  # Generates calibration frame & preview image
  python calibrate_rois.py --gui            # Interactive OpenCV GUI to drag & adjust ROIs
  python calibrate_rois.py --preset side    # Use Foreground, Middle, and Side Table (Default)
  python calibrate_rois.py --preset line    # Use Foreground, Middle, and Background Table
"""

import os
import sys
import json
import argparse
import cv2
import numpy as np

VIDEO_CANDIDATES = [
    os.getenv("CCTV_VIDEO_PATH", ""),
    "Mock_cctv1.MOV",
    "Mock_cctv1.mp4",
    "Mock_cctv1",
    "sample_cctv.mp4"
]

OUTPUT_JSON = "table_rois.json"
FRAME_OUT = "calibration_frame.jpg"
PREVIEW_OUT = "calibration_preview.jpg"

# Baseline calibrated ROIs for Mock_cctv1 (Native 1080x1920 coordinates)
PRESETS = {
    # Default: Foreground Table, Middle Table, Side Table (Right Plaza)
    "side": {
        "Table_1": {
            "name": "Foreground Table",
            "zone": "Zone A - Front Main",
            "roi": [320, 1120, 1080, 1900],
            "description": "Large wooden picnic table in camera foreground"
        },
        "Table_2": {
            "name": "Middle Table",
            "zone": "Zone A - Center Dining",
            "roi": [170, 860, 680, 1120],
            "description": "Center dining table with concrete base"
        },
        "Table_3": {
            "name": "Side Table",
            "zone": "Zone A - Right Plaza",
            "roi": [740, 850, 1040, 1080],
            "description": "Plaza table under right storefront arcade"
        }
    },
    # Alternative: 3 Tables in the same dining row (Foreground, Middle, Background)
    "line": {
        "Table_1": {
            "name": "Foreground Table",
            "zone": "Zone A - Front Main",
            "roi": [320, 1120, 1080, 1900],
            "description": "Large wooden picnic table in camera foreground"
        },
        "Table_2": {
            "name": "Middle Table",
            "zone": "Zone A - Center Dining",
            "roi": [170, 860, 680, 1120],
            "description": "Center dining table with concrete base"
        },
        "Table_3": {
            "name": "Background Table",
            "zone": "Zone A - Perimeter Rear",
            "roi": [160, 720, 480, 920],
            "description": "Third table back in the dining row"
        }
    }
}

def find_video_source() -> str:
    for path in VIDEO_CANDIDATES:
        if path and os.path.exists(path):
            return path
    return "Mock_cctv1.MOV"

def extract_reference_frame(video_path: str, target_sec: float = 0.5) -> np.ndarray:
    print(f"[Calibrate] Opening video: {video_path}...")
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise FileNotFoundError(f"Could not open video file: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    target_frame = int(target_sec * fps)
    cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)

    ret, frame = cap.read()
    cap.release()

    if not ret or frame is None:
        raise RuntimeError("Failed to read reference frame from video.")

    h, w = frame.shape[:2]
    print(f"[Calibrate] Extracted reference frame: {w}x{h} at {target_sec}s.")
    cv2.imwrite(FRAME_OUT, frame)
    print(f"[Calibrate] Saved clean reference frame to: {FRAME_OUT}")
    return frame

def draw_rois_on_image(image: np.ndarray, rois_data: dict) -> np.ndarray:
    annotated = image.copy()
    colors = {
        "Table_1": (0, 230, 100),   # Vibrant Emerald Green
        "Table_2": (0, 180, 255),   # Vibrant Amber / Gold
        "Table_3": (255, 120, 0),   # Vibrant Cyan / Blue
    }

    for table_id, data in rois_data.items():
        roi = data.get("roi") if isinstance(data, dict) else data
        name = data.get("name", table_id) if isinstance(data, dict) else table_id
        x1, y1, x2, y2 = [int(v) for v in roi]
        color = colors.get(table_id, (0, 255, 0))

        # Semi-transparent fill
        overlay = annotated.copy()
        cv2.rectangle(overlay, (x1, y1), (x2, y2), color, -1)
        cv2.addWeighted(overlay, 0.20, annotated, 0.80, 0, annotated)

        # Border
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 4)

        # Label tag
        label = f"{name} ({table_id}): [{x1},{y1},{x2},{y2}]"
        (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
        cv2.rectangle(annotated, (x1, max(30, y1 - lh - 14)), (x1 + lw + 16, y1), color, -1)
        cv2.putText(annotated, label, (x1 + 8, y1 - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)

    return annotated

def save_rois_json(rois_data: dict, filepath: str = OUTPUT_JSON):
    with open(filepath, "w") as f:
        json.dump(rois_data, f, indent=2)
    print(f"[Calibrate] Successfully saved Table ROIs to: {os.path.abspath(filepath)}")

def load_rois_json(filepath: str = OUTPUT_JSON) -> dict:
    if os.path.exists(filepath):
        try:
            with open(filepath, "r") as f:
                data = json.load(f)
            print(f"[Calibrate] Loaded existing ROIs from {filepath}")
            return data
        except Exception as e:
            print(f"[Calibrate Warning] Failed to load {filepath}: {e}")
    return PRESETS["side"]

def run_interactive_gui(frame: np.ndarray, current_rois: dict):
    """Interactive OpenCV GUI allowing users to click and drag new boxes."""
    print("\n--- Interactive ROI Calibration GUI ---")
    print("Controls:")
    print("  - Select Table: Press '1', '2', or '3'")
    print("  - Drag mouse on the image to draw new bounding box [x1, y1, x2, y2]")
    print("  - Press 's' to Save to table_rois.json and exit")
    print("  - Press 'q' or ESC to Cancel without saving\n")

    selected_table = "Table_1"
    temp_rois = json.loads(json.dumps(current_rois))
    drawing = False
    start_pt = None
    curr_pt = None

    # Work on a scaled display copy for smaller laptop screens
    h, w = frame.shape[:2]
    scale = min(1.0, 900.0 / h)
    disp_w, disp_h = int(w * scale), int(h * scale)

    def mouse_callback(event, x, y, flags, param):
        nonlocal drawing, start_pt, curr_pt, temp_rois, selected_table
        orig_x, orig_y = int(x / scale), int(y / scale)

        if event == cv2.EVENT_LBUTTONDOWN:
            drawing = True
            start_pt = (orig_x, orig_y)
            curr_pt = (orig_x, orig_y)
        elif event == cv2.EVENT_MOUSEMOVE and drawing:
            curr_pt = (orig_x, orig_y)
        elif event == cv2.EVENT_LBUTTONUP and drawing:
            drawing = False
            x1 = min(start_pt[0], orig_x)
            y1 = min(start_pt[1], orig_y)
            x2 = max(start_pt[0], orig_x)
            y2 = max(start_pt[1], orig_y)
            if abs(x2 - x1) > 20 and abs(y2 - y1) > 20:
                if isinstance(temp_rois[selected_table], dict):
                    temp_rois[selected_table]["roi"] = [x1, y1, x2, y2]
                else:
                    temp_rois[selected_table] = [x1, y1, x2, y2]
                print(f"Updated {selected_table} ROI -> [{x1}, {y1}, {x2}, {y2}]")

    win_name = "Table ROI Calibration (Press 's' to Save, '1'/'2'/'3' to Select)"
    cv2.namedWindow(win_name, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(win_name, mouse_callback)

    while True:
        canvas = draw_rois_on_image(frame, temp_rois)
        if drawing and start_pt and curr_pt:
            cv2.rectangle(canvas, start_pt, curr_pt, (0, 255, 255), 3)

        # Draw HUD instruction
        cv2.rectangle(canvas, (0, 0), (w, 60), (20, 20, 20), -1)
        msg = f"Editing: {selected_table} | '1','2','3'=Select | Drag Mouse=Box | 's'=Save | 'q'=Quit"
        cv2.putText(canvas, msg, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)

        disp = cv2.resize(canvas, (disp_w, disp_h))
        cv2.imshow(win_name, disp)
        key = cv2.waitKey(20) & 0xFF

        if key in [ord('1'), ord('2'), ord('3')]:
            selected_table = f"Table_{chr(key)}"
            print(f"Active editing table: {selected_table}")
        elif key == ord('s'):
            save_rois_json(temp_rois, OUTPUT_JSON)
            annotated = draw_rois_on_image(frame, temp_rois)
            cv2.imwrite(PREVIEW_OUT, annotated)
            print("Saved successfully. Exiting GUI.")
            break
        elif key in [ord('q'), 27]: # 'q' or ESC
            print("Exited without saving.")
            break

    cv2.destroyAllWindows()

def main():
    parser = argparse.ArgumentParser(description="Calibrate Table ROIs for CCTV video")
    parser.add_argument("--video", type=str, default="", help="Path to CCTV video file")
    parser.add_argument("--preset", type=str, choices=["side", "line"], default="side",
                        help="Choose preset: 'side' (Foreground, Middle, Side) or 'line' (Foreground, Middle, Background)")
    parser.add_argument("--gui", action="store_true", help="Launch interactive OpenCV GUI window to draw ROIs")
    parser.add_argument("--save", action="store_true", default=True, help="Save to table_rois.json")
    args = parser.parse_args()

    video_path = args.video if args.video else find_video_source()
    frame = extract_reference_frame(video_path)

    # Load from existing JSON or choose requested preset
    if os.path.exists(OUTPUT_JSON):
        rois = load_rois_json(OUTPUT_JSON)
    else:
        rois = PRESETS[args.preset]

    if args.gui:
        try:
            run_interactive_gui(frame, rois)
            return
        except Exception as e:
            print(f"[Notice] Interactive GUI not available ({e}). Proceeding in CLI mode.")

    # Export preview image
    annotated = draw_rois_on_image(frame, rois)
    cv2.imwrite(PREVIEW_OUT, annotated)
    print(f"[Calibrate] Exported visual verification image: {PREVIEW_OUT}")

    if args.save:
        save_rois_json(rois, OUTPUT_JSON)

    print("\n--- Current Table ROIs Configuration ---")
    print(json.dumps(rois, indent=2))
    print(f"\n[Check] View '{PREVIEW_OUT}' to visually confirm the table alignments.")

if __name__ == "__main__":
    main()
