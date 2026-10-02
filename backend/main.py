"""
Smart Space & Energy Optimizer - Backend & AI Engine
---------------------------------------------------
- FastAPI backend server
- Real-time CCTV analysis from local video Mock_cctv1 (MOV / MP4)
- YOLOv8s (Class 0: Person) with 0.18 confidence threshold for dim/cafeteria environments
- Native resolution processing (no squashing or black bars)
- Expanded Middle_Table ROI covering seated patron
- Dual occupancy check: Center point (cx, cy) OR bounding box overlap (>=20%)
- REST API (/api/tables), WebSocket (/ws), and Live MJPEG stream (/video_feed)
"""

import os
import sys
import time
import json
import asyncio
import threading
from typing import Dict, Any, List, Tuple

import cv2
import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, HTMLResponse, JSONResponse

try:
    from ultralytics import YOLO
    HAS_ULTRALYTICS = True
except ImportError:
    HAS_ULTRALYTICS = False
    YOLO = None

# ==========================================
# 1. VIDEO SOURCE & MODEL CONFIGURATION
# ==========================================
def resolve_video_source() -> str:
    """Finds Mock_cctv1 video file with various common extensions."""
    env_source = os.getenv("CCTV_VIDEO_PATH")
    if env_source and os.path.exists(env_source):
        return env_source

    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        "Mock_cctv1.MOV",
        "Mock_cctv1.mov",
        "Mock_cctv1.mp4",
        "Mock_cctv1",
        "sample_cctv.mp4",
        os.path.join(base_dir, "Mock_cctv1.MOV"),
        os.path.join(base_dir, "Mock_cctv1.mov"),
        os.path.join(base_dir, "Mock_cctv1.mp4"),
        os.path.join(base_dir, "sample_cctv.mp4"),
        os.path.join("backend", "Mock_cctv1.MOV"),
        os.path.join("backend", "Mock_cctv1.mp4"),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return os.path.join(base_dir, "Mock_cctv1.MOV")

VIDEO_SOURCE = resolve_video_source()

def resolve_roi_path() -> str:
    env_path = os.getenv("TABLE_ROIS_PATH")
    if env_path and os.path.exists(env_path):
        return env_path
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        "table_rois.json",
        os.path.join(base_dir, "table_rois.json"),
        os.path.join("backend", "table_rois.json"),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return os.path.join(base_dir, "table_rois.json")

ROI_CONFIG_PATH = resolve_roi_path()

def resolve_model_path() -> str:
    env_model = os.getenv("YOLO_MODEL")
    if env_model and os.path.exists(env_model):
        return env_model
    candidates = [
        "yolov8s.pt",
        os.path.join(os.path.dirname(__file__), "yolov8s.pt"),
        os.path.join("backend", "yolov8s.pt"),
        "yolov8n.pt"
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return "yolov8s.pt"

YOLO_MODEL_NAME = resolve_model_path()
CONFIDENCE_THRESHOLD = 0.18

# Hardware acceleration & inference optimization
try:
    import torch
    HAS_TORCH = True
    YOLO_DEVICE = 0 if torch.cuda.is_available() else "cpu"
    if YOLO_DEVICE == "cpu":
        # Prevent PyTorch from starving OpenCV decoding threads
        torch.set_num_threads(max(1, min(4, (os.cpu_count() or 4) // 2)))
except ImportError:
    HAS_TORCH = False
    YOLO_DEVICE = "cpu"

YOLO_IMGSZ = int(os.getenv("YOLO_IMGSZ", "480"))      # 480 for optimized high-speed inference (4x speedup)
INFERENCE_INTERVAL_FRAMES = 7                        # Run AI inference every 6-8 frames
INFERENCE_TIME_INTERVAL_SEC = 0.25                   # Minimum wall-clock interval between AI inferences (~0.25-0.3s)

# Expanded baseline ROIs for Mock_cctv1 (1080x1920 native baseline)
# Middle_Table is expanded higher up (740) and further right (780) to cover the bench and seated patron
DEFAULT_TABLE_ROIS = {
    "Foreground_Table": [320, 1180, 1080, 1920],  # Foreground large picnic table
    "Middle_Table": [140, 740, 780, 1200],        # Middle table & bench (expanded)
    "Side_Table": [740, 850, 1040, 1080],         # Side table (Right plaza arcade)
}

CALIBRATED_WIDTH = 1080
CALIBRATED_HEIGHT = 1920

def load_table_rois() -> Tuple[Dict[str, List[int]], Dict[str, Any]]:
    """Loads table ROIs and metadata from table_rois.json with fallback defaults."""
    if os.path.exists(ROI_CONFIG_PATH):
        try:
            with open(ROI_CONFIG_PATH, "r") as f:
                data = json.load(f)
            rois = {}
            meta = {}
            # Prioritize semantic table keys
            preferred_keys = ["Foreground_Table", "Middle_Table", "Side_Table"]
            for k in preferred_keys:
                if k in data:
                    v = data[k]
                    roi = v["roi"] if isinstance(v, dict) and "roi" in v else v
                    rois[k] = [int(x) for x in roi]
                    meta[k] = v if isinstance(v, dict) else {"name": k, "roi": rois[k]}

            # Fallback if preferred keys not found
            if not rois:
                for k, v in data.items():
                    roi = v["roi"] if isinstance(v, dict) and "roi" in v else v
                    rois[k] = [int(x) for x in roi]
                    meta[k] = v if isinstance(v, dict) else {"name": k, "roi": rois[k]}

            if rois:
                print(f"[Config] Successfully loaded {len(rois)} table ROIs from {ROI_CONFIG_PATH}")
                return rois, meta
        except Exception as e:
            print(f"[Config Warning] Error reading {ROI_CONFIG_PATH}: {e}")

    print("[Config] Using default calibrated table ROIs with expanded Middle_Table.")
    return DEFAULT_TABLE_ROIS, {k: {"name": k.replace("_", " "), "roi": v} for k, v in DEFAULT_TABLE_ROIS.items()}

TABLE_ROIS, TABLE_META = load_table_rois()

# ==========================================
# 2. FASTAPI APP INITIALIZATION & CORS
# ==========================================
app = FastAPI(
    title="Smart Space & Energy Optimizer API",
    description="Real-time CCTV table occupancy detection & HVAC energy optimization backend",
    version="1.2.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# 3. GLOBAL STATE & THREAD LOCK
# ==========================================
state_lock = threading.Lock()

# Initial table states with both key styles for compatibility
initial_tables = {
    "Middle_Table": "Empty",
    "Foreground_Table": "Empty",
    "Side_Table": "Empty",
    "Table_1": "Empty",
    "Table_2": "Empty",
    "Table_3": "Empty"
}

app_state: Dict[str, Any] = {
    "tables": initial_tables,
    "table_metadata": TABLE_META,
    "total_persons": 0,
    "fps": 0.0,
    "video_info": {
        "source": VIDEO_SOURCE,
        "resolution": "1080x1920",
        "aspect_ratio": "9:16"
    },
    "hvac_metrics": {
        "zone_a_power_reduction_pct": 40,
        "energy_status_text": "Zone A HVAC Power: Reduced by 40% due to zero occupancy",
        "hvac_fan_mode": "Eco Low (35% Speed)",
        "estimated_power_kw": 3.6,
        "co2_saved_kg": 13.7,
        "temperature_setpoint_c": 26.0
    },
    "latest_jpeg_frame": None,
    "last_updated": time.time()
}

connected_websockets: List[WebSocket] = []

# ==========================================
# 4. HVAC ENERGY SAVINGS CALCULATION
# ==========================================
def calculate_hvac_metrics(occupied_count: int, total_tables: int = 3) -> Dict[str, Any]:
    empty_tables = max(0, total_tables - occupied_count)
    if occupied_count == 0:
        reduction_pct = 40
        status_text = "Zone A HVAC Power: Reduced by 40% due to zero occupancy"
        fan_mode = "Eco Low (35% Speed)"
        power_kw = 3.6
        temp_setpoint = 26.0
    elif occupied_count == 1:
        reduction_pct = 25
        status_text = f"Zone A HVAC Power: Reduced by 25% due to low occupancy (1/{total_tables} tables)"
        fan_mode = "Eco Moderate (55% Speed)"
        power_kw = 5.4
        temp_setpoint = 25.0
    elif occupied_count == 2:
        reduction_pct = 15
        status_text = f"Zone A HVAC Power: Reduced by 15% due to moderate occupancy (2/{total_tables} tables)"
        fan_mode = "Normal (75% Speed)"
        power_kw = 7.1
        temp_setpoint = 24.0
    else:
        reduction_pct = 0
        status_text = f"Zone A HVAC Power: Operating at 100% capacity due to full occupancy ({total_tables}/{total_tables} tables)"
        fan_mode = "Max Performance (95% Speed)"
        power_kw = 9.2
        temp_setpoint = 23.0

    return {
        "zone_a_power_reduction_pct": reduction_pct,
        "energy_status_text": status_text,
        "hvac_fan_mode": fan_mode,
        "estimated_power_kw": power_kw,
        "co2_saved_kg": round(empty_tables * 4.15 + 1.2, 1),
        "temperature_setpoint_c": temp_setpoint
    }

# ==========================================
# 5. ASPECT-RATIO PRESERVING ROI SCALER
# ==========================================
def get_scaled_rois(frame_w: int, frame_h: int) -> Dict[str, List[int]]:
    """Proportionally scales ROIs if input dimensions differ from baseline (1080x1920)."""
    if frame_w == CALIBRATED_WIDTH and frame_h == CALIBRATED_HEIGHT:
        return TABLE_ROIS

    sx = frame_w / float(CALIBRATED_WIDTH)
    sy = frame_h / float(CALIBRATED_HEIGHT)
    return {k: [int(v[0] * sx), int(v[1] * sy), int(v[2] * sx), int(v[3] * sy)] for k, v in TABLE_ROIS.items()}

# ==========================================
# 6. DUAL OCCUPANCY CHECK LOGIC
# ==========================================
def check_occupancy(person_bbox: Tuple[int, int, int, int], person_center: Tuple[int, int], table_roi: List[int]) -> bool:
    """
    Checks if a detected person occupies a table ROI:
    1. Center point (cx, cy) falls within the table ROI, OR
    2. A significant portion (>= 20%) of the person's bounding box overlaps with the table ROI.
    """
    cx, cy = person_center
    rx1, ry1, rx2, ry2 = table_roi

    # 1. Center Point Check
    if rx1 <= cx <= rx2 and ry1 <= cy <= ry2:
        return True

    # 2. Box Overlap Check
    bx1, by1, bx2, by2 = person_bbox
    ix1 = max(bx1, rx1)
    iy1 = max(by1, ry1)
    ix2 = min(bx2, rx2)
    iy2 = min(by2, ry2)

    if ix2 > ix1 and iy2 > iy1:
        intersection_area = (ix2 - ix1) * (iy2 - iy1)
        person_area = max(1, (bx2 - bx1) * (by2 - by1))
        overlap_ratio = intersection_area / float(person_area)
        if overlap_ratio >= 0.20:
            return True

    return False

# ==========================================
# 7. TIME-BASED PERSISTENCE & DEBOUNCE FILTER
# ==========================================
DWELL_TIME_THRESHOLD = 2.5        # Continuous dwell time required before marking "Occupied" (Debounce)
CLEARANCE_TIME_THRESHOLD = 2.0    # Continuous absence time required before reverting to "Empty" (Buffer)
DETECTION_DROPOUT_TOLERANCE = 0.4  # Grace period for momentary detector dropouts

# Table tracking states across frames:
# table_trackers[table_name] = {
#     "status": "Empty" | "Occupied",
#     "presence_start": float | None,
#     "absence_start": float | None,
#     "dwell": float,
#     "clearance": float,
#     "visual_state": "EMPTY" | "CONFIRMING" | "OCCUPIED" | "CLEARING",
#     "display_label": str
# }
table_trackers: Dict[str, Dict[str, Any]] = {}

def update_table_persistence(active_rois: Dict[str, List[int]], raw_occupancy: Dict[str, bool], current_time: float) -> Tuple[Dict[str, str], Dict[str, Dict[str, Any]]]:
    """
    Evaluates temporal persistence for each table:
    1. Debounce Filter: A person must continuously stay in ROI for >= 2.5s to flip from 'Empty' to 'Occupied'.
       Passing through in < 2.5s is ignored (remains 'Empty').
    2. Clearance Buffer: Once 'Occupied', ROI must be empty for >= 2.0s before reverting to 'Empty' (anti-flicker).
    3. Visual States: 'EMPTY', 'CONFIRMING' (with elapsed time), 'OCCUPIED', 'CLEARING' (with buffer timer).
    """
    global table_trackers
    confirmed_status = {}
    display_info = {}

    for table_name in active_rois.keys():
        if table_name not in table_trackers:
            table_trackers[table_name] = {
                "status": "Empty",
                "presence_start": None,
                "absence_start": None,
                "dwell": 0.0,
                "clearance": 0.0,
                "visual_state": "EMPTY",
                "display_label": "EMPTY"
            }

        t = table_trackers[table_name]
        is_present = raw_occupancy.get(table_name, False)

        if is_present:
            # Person is detected inside the table's ROI
            t["absence_start"] = None
            t["clearance"] = 0.0

            if t["presence_start"] is None:
                t["presence_start"] = current_time

            dwell = current_time - t["presence_start"]
            t["dwell"] = dwell

            if t["status"] == "Empty":
                if dwell >= DWELL_TIME_THRESHOLD:
                    # Dwell threshold met -> Confirmed Occupied!
                    t["status"] = "Occupied"
                    t["visual_state"] = "OCCUPIED"
                    t["display_label"] = "OCCUPIED"
                else:
                    # Lingering in confirmation window (0 to 2.5s) -> filter out walk-throughs
                    t["status"] = "Empty"
                    t["visual_state"] = "CONFIRMING"
                    t["display_label"] = f"CONFIRMING: {dwell:.1f}s / {DWELL_TIME_THRESHOLD:.1f}s"
            else:
                # Already confirmed Occupied
                t["visual_state"] = "OCCUPIED"
                t["display_label"] = "OCCUPIED"

        else:
            # ROI is currently empty
            if t["absence_start"] is None:
                t["absence_start"] = current_time

            clear_dur = current_time - t["absence_start"]
            t["clearance"] = clear_dur

            if t["status"] == "Occupied":
                # Clearance buffer window (0 to 2.0s)
                if clear_dur >= CLEARANCE_TIME_THRESHOLD:
                    # Table continuously clear for >= 2.0s -> Revert to Empty
                    t["status"] = "Empty"
                    t["presence_start"] = None
                    t["dwell"] = 0.0
                    t["visual_state"] = "EMPTY"
                    t["display_label"] = "EMPTY"
                else:
                    # Inside clearance buffer -> Hold Occupied to prevent flicker
                    t["status"] = "Occupied"
                    t["visual_state"] = "CLEARING"
                    t["display_label"] = f"CLEARING: {clear_dur:.1f}s / {CLEARANCE_TIME_THRESHOLD:.1f}s"
            else:
                # Table is Empty. Reset presence counter once absence exceeds small dropout tolerance
                if clear_dur >= DETECTION_DROPOUT_TOLERANCE:
                    t["presence_start"] = None
                    t["dwell"] = 0.0
                t["visual_state"] = "EMPTY"
                t["display_label"] = "EMPTY"

        confirmed_status[table_name] = t["status"]
        display_info[table_name] = dict(t)

    return confirmed_status, display_info

# ==========================================
# 8. AI CCTV INFERENCE & OCCUPANCY WORKER (DECOUPLED & REAL-TIME SYNC)
# ==========================================
def ai_video_worker():
    global app_state

    # 1. Load YOLOv8s Model with hardware acceleration & imgsz optimization
    model = None
    if HAS_ULTRALYTICS and YOLO is not None:
        try:
            print(f"[AI Worker] Loading {YOLO_MODEL_NAME} (Device: {YOLO_DEVICE}, Imgsz: {YOLO_IMGSZ})...")
            model = YOLO(YOLO_MODEL_NAME)
            print(f"[AI Worker] {YOLO_MODEL_NAME} loaded successfully on {YOLO_DEVICE}.")
        except Exception as e:
            print(f"[AI Worker Notice] Could not load {YOLO_MODEL_NAME} ({e}), falling back to yolov8n.pt...")
            try:
                model = YOLO("yolov8n.pt")
            except Exception:
                model = None

    # Fallback OpenCV HOG Person Detector if YOLO is unavailable
    hog_detector = None
    if model is None:
        try:
            hog_detector = cv2.HOGDescriptor()
            hog_detector.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
            print("[AI Worker] Initialized OpenCV HOG Person Detector fallback.")
        except Exception as e:
            print(f"[AI Worker] HOG fallback failed: {e}")

    # 2. Open Video Stream & Detect Native FPS
    video_path = resolve_video_source()
    print(f"[AI Worker] Streaming from CCTV Video: {video_path}")
    cap = cv2.VideoCapture(video_path)

    native_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    if native_fps <= 0 or native_fps > 120:
        native_fps = 30.0
    frame_duration = 1.0 / native_fps
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total_frames <= 0:
        total_frames = 1289

    print(f"[AI Worker] Real-Time Sync Active: Native FPS={native_fps:.2f}, Total Frames={total_frames}")

    # ------------------------------------------------------------------
    # 3. DECOUPLED AI INFERENCE CACHE & STATE SYNCHRONIZATION
    # ------------------------------------------------------------------
    sync_lock = threading.Lock()
    latest_capture_frame = None
    latest_capture_time = 0.0
    ai_worker_running = True

    # Cached AI detections and table occupancy states for intermediate frames
    cached_detections = []
    cached_tables_status = {k: "Empty" for k in TABLE_ROIS.keys()}
    cached_display_info = {
        k: {
            "status": "Empty",
            "presence_start": None,
            "absence_start": None,
            "dwell": 0.0,
            "clearance": 0.0,
            "visual_state": "EMPTY",
            "display_label": "EMPTY"
        }
        for k in TABLE_ROIS.keys()
    }
    cached_occupied_count = 0
    cached_hvac_data = calculate_hvac_metrics(0, total_tables=3)

    def async_ai_inference_worker():
        nonlocal cached_detections, cached_tables_status, cached_display_info, cached_occupied_count, cached_hvac_data
        last_inference_wall_time = 0.0

        while ai_worker_running:
            current_time = time.time()
            # Enforce frame skipping interval: run inference once every 6-8 frames (~0.22s)
            if current_time - last_inference_wall_time < INFERENCE_TIME_INTERVAL_SEC:
                time.sleep(0.01)
                continue

            frame_to_analyze = None
            sample_time = current_time
            with sync_lock:
                if latest_capture_frame is not None:
                    frame_to_analyze = latest_capture_frame.copy()
                    sample_time = latest_capture_time

            if frame_to_analyze is None:
                time.sleep(0.01)
                continue

            last_inference_wall_time = time.time()
            h_proc, w_proc = frame_to_analyze.shape[:2]
            active_rois_proc = get_scaled_rois(w_proc, h_proc)

            # 1. Run YOLO inference with imgsz=480 and device optimization
            new_detections = []
            if model is not None:
                try:
                    results = model(
                        frame_to_analyze,
                        classes=[0],
                        conf=CONFIDENCE_THRESHOLD,
                        imgsz=YOLO_IMGSZ,
                        device=YOLO_DEVICE,
                        verbose=False
                    )
                    for r in results:
                        for box in r.boxes:
                            bx1, by1, bx2, by2 = box.xyxy[0].cpu().numpy().astype(int)
                            conf = float(box.conf[0].cpu().numpy())
                            cx = int((bx1 + bx2) / 2)
                            cy = int((by1 + by2) / 2)
                            new_detections.append({
                                "center": (cx, cy),
                                "bbox": (bx1, by1, bx2, by2),
                                "conf": conf
                            })
                except Exception as err:
                    print(f"[AI Inference Error]: {err}")
            elif hog_detector is not None:
                scale_hog = 800.0 / h_proc
                small = cv2.resize(frame_to_analyze, (int(w_proc * scale_hog), 800))
                boxes, weights = hog_detector.detectMultiScale(small, winStride=(8, 8), padding=(8, 8), scale=1.05)
                for (bx, by, bw, bh), weight in zip(boxes, weights):
                    if weight > 0.04:
                        b = (int(bx / scale_hog), int(by / scale_hog), int((bx + bw) / scale_hog), int((by + bh) / scale_hog))
                        cx = int((b[0] + b[2]) / 2)
                        cy = int((b[1] + b[3]) / 2)
                        new_detections.append({
                            "center": (cx, cy),
                            "bbox": b,
                            "conf": round(float(weight), 2)
                        })

            # 2. Occupancy Logic & Debounce Persistence Filter
            raw_occupancy = {table_name: False for table_name in active_rois_proc.keys()}
            for det in new_detections:
                bbox = det["bbox"]
                center = det["center"]
                for table_name, roi in active_rois_proc.items():
                    if check_occupancy(bbox, center, roi):
                        raw_occupancy[table_name] = True

            debounced_tables, display_info = update_table_persistence(
                active_rois_proc,
                raw_occupancy,
                current_time=sample_time
            )

            primary_keys = [k for k in ["Foreground_Table", "Middle_Table", "Side_Table"] if k in debounced_tables]
            if not primary_keys:
                primary_keys = list(debounced_tables.keys())[:3]

            occ_count = sum(1 for k in primary_keys if debounced_tables.get(k) == "Occupied")
            hvac = calculate_hvac_metrics(occ_count, total_tables=len(primary_keys))

            with sync_lock:
                cached_detections = new_detections
                cached_tables_status = debounced_tables
                cached_display_info = display_info
                cached_occupied_count = occ_count
                cached_hvac_data = hvac

    threading.Thread(target=async_ai_inference_worker, daemon=True).start()

    # ------------------------------------------------------------------
    # 4. REAL-TIME PLAYBACK & STREAMING LOOP (Native 30 FPS Synchronized)
    # ------------------------------------------------------------------
    stream_start_time = time.time()
    fps_start_time = time.time()
    fps_frames = 0
    current_fps = 0.0

    while True:
        frame_start = time.time()

        # Real-Time Playback Synchronization:
        # Calculate expected frame index based on wall-clock time elapsed
        elapsed_real_time = time.time() - stream_start_time
        expected_frame_idx = int(elapsed_real_time * native_fps) % max(1, total_frames)
        current_frame_pos = int(cap.get(cv2.CAP_PROP_POS_FRAMES))

        # Check and compensate for playback drift
        frame_lag = expected_frame_idx - current_frame_pos
        if frame_lag > 15 or frame_lag < -10:
            # Drop lagging frames and jump directly via cap.set
            cap.set(cv2.CAP_PROP_POS_FRAMES, expected_frame_idx)
        elif frame_lag > 0:
            # Advance quickly for minor frame drops to maintain real-time sync
            for _ in range(frame_lag):
                cap.grab()

        ret, frame = cap.read()
        if not ret or frame is None:
            # End of video reached -> loop seamlessly to frame 0
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            stream_start_time = time.time()
            time.sleep(0.01)
            continue

        fps_frames += 1
        if time.time() - fps_start_time >= 1.0:
            current_fps = round(fps_frames / (time.time() - fps_start_time), 1)
            fps_frames = 0
            fps_start_time = time.time()

        h, w = frame.shape[:2]
        active_rois = get_scaled_rois(w, h)

        # Share latest frame with AI worker and fetch cached detection state for intermediate frames
        with sync_lock:
            latest_capture_frame = frame
            latest_capture_time = time.time()

            active_dets = list(cached_detections)
            active_tables_status = dict(cached_tables_status)
            active_display_info = dict(cached_display_info)
            active_occupied_count = cached_occupied_count
            active_hvac_data = dict(cached_hvac_data)

        # ------------------------------------------------------------------
        # 5. VISUAL ANNOTATION & STREAM GENERATION
        # ------------------------------------------------------------------
        annotated_frame = frame.copy()

        # 1. Draw Table ROIs with Debounced State & Visual Progress Bar
        for table_name, (rx1, ry1, rx2, ry2) in active_rois.items():
            t_data = active_display_info.get(table_name, {})
            v_state = t_data.get("visual_state", "EMPTY")
            dwell = t_data.get("dwell", 0.0)
            clearance = t_data.get("clearance", 0.0)

            clean_name = table_name.replace("_", " ")

            if v_state == "OCCUPIED":
                # Locked Occupied: Vivid Crimson Red
                border_color = (50, 50, 235)
                fill_color = (40, 40, 220)
                badge_bg = (50, 50, 235)
                text_color = (255, 255, 255)
                badge_text = f"{clean_name}: OCCUPIED"
                border_thick = 4
                fill_alpha = 0.22
            elif v_state == "CONFIRMING":
                # Confirmation Window (0s - 2.5s): Vibrant Gold / Yellow
                border_color = (0, 215, 255)  # BGR Yellow / Gold
                fill_color = (0, 200, 255)
                badge_bg = (0, 215, 255)
                text_color = (15, 15, 15)     # High-contrast dark text
                badge_text = f"{clean_name}: CONFIRMING {dwell:.1f}s / {DWELL_TIME_THRESHOLD:.1f}s"
                border_thick = 4
                fill_alpha = 0.22
            elif v_state == "CLEARING":
                # Clearance Buffer (0s - 2.0s): Amber Orange
                border_color = (30, 140, 255) # BGR Orange
                fill_color = (30, 130, 240)
                badge_bg = (30, 140, 255)
                text_color = (255, 255, 255)
                badge_text = f"{clean_name}: CLEARING {clearance:.1f}s / {CLEARANCE_TIME_THRESHOLD:.1f}s"
                border_thick = 4
                fill_alpha = 0.20
            else:
                # Confirmed Empty: Fresh Emerald Green
                border_color = (0, 220, 100)
                fill_color = (0, 200, 90)
                badge_bg = (0, 220, 100)
                text_color = (255, 255, 255)
                badge_text = f"{clean_name}: EMPTY"
                border_thick = 3
                fill_alpha = 0.16

            # A. Translucent ROI Tint
            overlay = annotated_frame.copy()
            cv2.rectangle(overlay, (rx1, ry1), (rx2, ry2), fill_color, -1)
            cv2.addWeighted(overlay, fill_alpha, annotated_frame, 1.0 - fill_alpha, 0, annotated_frame)

            # B. Table Boundary Box
            cv2.rectangle(annotated_frame, (rx1, ry1), (rx2, ry2), border_color, border_thick)

            # C. Top Header Tag Badge
            (tw, th), _ = cv2.getTextSize(badge_text, cv2.FONT_HERSHEY_SIMPLEX, 0.70, 2)
            badge_w = max(tw + 24, 420)
            badge_h = 38
            badge_y1 = max(badge_h + 10, ry1 - 8)
            badge_y0 = badge_y1 - badge_h

            cv2.rectangle(annotated_frame, (rx1, badge_y0), (rx1 + badge_w, badge_y1), badge_bg, -1)
            cv2.putText(annotated_frame, badge_text, (rx1 + 10, badge_y1 - 11),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.68, text_color, 2)

            # D. Dynamic Dwell / Clearance Progress Bar
            if v_state == "CONFIRMING":
                prog = min(1.0, max(0.0, dwell / DWELL_TIME_THRESHOLD))
                bar_h = 6
                cv2.rectangle(annotated_frame, (rx1, badge_y1), (rx1 + badge_w, badge_y1 + bar_h), (35, 35, 35), -1)
                cv2.rectangle(annotated_frame, (rx1, badge_y1), (rx1 + int(badge_w * prog), badge_y1 + bar_h), (0, 255, 255), -1)
            elif v_state == "CLEARING":
                prog = 1.0 - min(1.0, max(0.0, clearance / CLEARANCE_TIME_THRESHOLD))
                bar_h = 6
                cv2.rectangle(annotated_frame, (rx1, badge_y1), (rx1 + badge_w, badge_y1 + bar_h), (35, 35, 35), -1)
                cv2.rectangle(annotated_frame, (rx1, badge_y1), (rx1 + int(badge_w * prog), badge_y1 + bar_h), (30, 140, 255), -1)

        # 2. Draw Person Bounding Boxes & Prominent Center Dots (using cached active detections)
        for det in active_dets:
            bx1, by1, bx2, by2 = det["bbox"]
            cx, cy = det["center"]

            cv2.rectangle(annotated_frame, (bx1, by1), (bx2, by2), (0, 240, 255), 3)

            label = f"Person {det['conf']:.2f}"
            (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.65, 2)
            cv2.rectangle(annotated_frame, (bx1, max(30, by1 - lh - 12)), (bx1 + lw + 12, by1), (0, 240, 255), -1)
            cv2.putText(annotated_frame, label, (bx1 + 6, by1 - 6),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, (10, 10, 10), 2)

            cv2.circle(annotated_frame, (cx, cy), 9, (0, 255, 255), -1)
            cv2.circle(annotated_frame, (cx, cy), 11, (0, 0, 0), 2)

        # 3. Top HUD Banner
        hud_bg = annotated_frame.copy()
        cv2.rectangle(hud_bg, (0, 0), (w, 68), (18, 20, 24), -1)
        cv2.addWeighted(hud_bg, 0.78, annotated_frame, 0.22, 0, annotated_frame)

        primary_keys = [k for k in ["Foreground_Table", "Middle_Table", "Side_Table"] if k in active_rois]
        cv2.putText(annotated_frame, f"Mock_cctv1 | FPS: {current_fps} | OCCUPANCY: {active_occupied_count}/{len(primary_keys)}",
                    (20, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.78, (0, 230, 255), 2)
        cv2.putText(annotated_frame, f"HVAC SAVING: -{active_hvac_data['zone_a_power_reduction_pct']}%",
                    (w - 380, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.78, (100, 255, 100), 2)

        # 4. Proportional scaling without letterboxing or squashing
        target_stream_h = 800
        if h > target_stream_h:
            scale = target_stream_h / float(h)
            stream_frame = cv2.resize(annotated_frame, (int(w * scale), target_stream_h), interpolation=cv2.INTER_LINEAR)
        else:
            stream_frame = annotated_frame

        _, buffer = cv2.imencode('.jpg', stream_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])

        # 5. Update State with Table Aliases and Debounced Status
        full_table_map = dict(active_tables_status)
        if "Foreground_Table" in full_table_map:
            full_table_map["Table_1"] = full_table_map["Foreground_Table"]
        if "Middle_Table" in full_table_map:
            full_table_map["Table_2"] = full_table_map["Middle_Table"]
        if "Side_Table" in full_table_map:
            full_table_map["Table_3"] = full_table_map["Side_Table"]

        with state_lock:
            app_state["tables"] = full_table_map
            app_state["table_states"] = {
                k: {
                    "status": v["status"],
                    "visual_state": v["visual_state"],
                    "dwell_time": round(v.get("dwell", 0.0), 2),
                    "clearance_time": round(v.get("clearance", 0.0), 2),
                    "label": v.get("display_label", "")
                }
                for k, v in active_display_info.items()
            }
            app_state["total_persons"] = len(active_dets)
            app_state["fps"] = current_fps
            app_state["hvac_metrics"] = active_hvac_data
            app_state["latest_jpeg_frame"] = buffer.tobytes()
            app_state["video_info"] = {
                "source": os.path.basename(video_path),
                "resolution": f"{w}x{h}",
                "aspect_ratio": "9:16" if h > w else "16:9",
                "yolo_model": YOLO_MODEL_NAME,
                "confidence_threshold": CONFIDENCE_THRESHOLD,
                "dwell_threshold_sec": DWELL_TIME_THRESHOLD,
                "clearance_threshold_sec": CLEARANCE_TIME_THRESHOLD,
                "native_fps": native_fps,
                "imgsz": YOLO_IMGSZ,
                "device": str(YOLO_DEVICE)
            }
            app_state["last_updated"] = time.time()

        # Dynamic pacing sleep to guarantee exact native playback speed (30 FPS)
        elapsed_process = time.time() - frame_start
        sleep_budget = frame_duration - elapsed_process
        if sleep_budget > 0:
            time.sleep(sleep_budget)

threading.Thread(target=ai_video_worker, daemon=True).start()

# ==========================================
# 8. HTML VIEW TEMPLATE (CENTERED & RESPONSIVE)
# ==========================================
HTML_VIEW_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Smart Space & Energy Optimizer - Live AI CCTV</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
  <style>
    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }
    html, body {
      width: 100%;
      height: 100%;
      min-height: 100vh;
      background-color: #030712;
      color: #f8fafc;
      font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      overflow-x: hidden;
    }
    /* Full-height flexbox centering container */
    .cctv-viewport-container {
      display: flex;
      flex-direction: column;
      justify-content: center;
      align-items: center;
      min-height: 100vh;
      width: 100vw;
      padding: 1.5rem;
      background: radial-gradient(circle at 50% 10%, rgba(14, 165, 233, 0.12) 0%, transparent 60%),
                  radial-gradient(circle at 50% 90%, rgba(16, 185, 129, 0.08) 0%, transparent 50%),
                  #030712;
    }
    .cctv-card {
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      background: rgba(15, 23, 42, 0.85);
      border: 1px solid rgba(51, 65, 85, 0.65);
      border-radius: 1.5rem;
      padding: 1.25rem;
      box-shadow: 0 25px 60px -15px rgba(0, 0, 0, 0.85), 0 0 0 1px rgba(255, 255, 255, 0.05);
      backdrop-filter: blur(16px);
      max-width: 95vw;
    }
    .cctv-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      width: 100%;
      margin-bottom: 0.85rem;
      padding: 0 0.5rem;
    }
    .cctv-title {
      display: flex;
      align-items: center;
      gap: 0.6rem;
      font-size: 1.05rem;
      font-weight: 700;
      color: #f1f5f9;
      letter-spacing: -0.01em;
    }
    .cctv-title svg {
      color: #38bdf8;
    }
    .live-badge {
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      padding: 0.25rem 0.75rem;
      border-radius: 9999px;
      font-size: 0.72rem;
      font-weight: 700;
      font-family: 'JetBrains Mono', monospace;
      background: rgba(239, 68, 68, 0.15);
      color: #f87171;
      border: 1px solid rgba(239, 68, 68, 0.35);
    }
    .pulse-dot {
      width: 0.45rem;
      height: 0.45rem;
      border-radius: 50%;
      background: #ef4444;
      box-shadow: 0 0 10px #ef4444;
      animation: pulse 1.8s infinite;
    }
    @keyframes pulse {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.4; transform: scale(0.85); }
    }
    /* Centered video frame box */
    .video-frame-box {
      display: flex;
      justify-content: center;
      align-items: center;
      background: #000000;
      border-radius: 1rem;
      overflow: hidden;
      border: 1px solid #1e293b;
      box-shadow: inset 0 2px 12px rgba(0, 0, 0, 0.9);
    }
    /* Responsive scaling: max-height 85vh, width auto, preserve 9:16 aspect ratio */
    .video-frame-box img {
      max-height: 85vh;
      width: auto;
      object-fit: contain;
      display: block;
      border-radius: 0.85rem;
    }
    .cctv-footer {
      display: flex;
      justify-content: space-between;
      align-items: center;
      width: 100%;
      margin-top: 0.85rem;
      padding: 0 0.5rem;
      font-size: 0.75rem;
      color: #64748b;
      font-family: 'JetBrains Mono', monospace;
      flex-wrap: wrap;
      gap: 0.5rem;
    }
    .pill {
      background: rgba(30, 41, 59, 0.8);
      padding: 0.25rem 0.65rem;
      border-radius: 0.5rem;
      border: 1px solid rgba(51, 65, 85, 0.5);
      color: #94a3b8;
    }
    .pill strong {
      color: #38bdf8;
    }
  </style>
</head>
<body>
  <div class="cctv-viewport-container">
    <div class="cctv-card">
      <div class="cctv-header">
        <div class="cctv-title">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <path d="m22 8-6 4 6 4V8Z"/>
            <rect width="14" height="12" x="2" y="6" rx="2" ry="2"/>
          </svg>
          Smart Space &amp; Energy Optimizer • AI CCTV
        </div>
        <div class="live-badge">
          <span class="pulse-dot"></span> LIVE CCTV STREAM
        </div>
      </div>

      <div class="video-frame-box">
        <img src="/video_feed" alt="Smart Space AI - Live CCTV Stream" />
      </div>

      <div class="cctv-footer">
        <span class="pill">Source: <strong>Mock_cctv1</strong> (9:16 Portrait)</span>
        <span class="pill">Debounce: <strong>2.5s Dwell / 2.0s Clear</strong></span>
        <span class="pill">Scaling: <strong>max-height: 85vh (contain)</strong></span>
      </div>
    </div>
  </div>
</body>
</html>
"""

# ==========================================
# 9. REST API & WEB ENDPOINTS
# ==========================================
@app.get("/")
def root(request: Request):
    """Returns HTML CCTV player for browser visits, or JSON API metadata for REST clients."""
    accept = request.headers.get("accept", "")
    if "text/html" in accept and "application/json" not in accept:
        return HTMLResponse(content=HTML_VIEW_TEMPLATE)
    return {
        "project": "Smart Space & Energy Optimizer",
        "video_source": app_state["video_info"],
        "status": "online",
        "endpoints": ["/api/tables", "/api/status", "/video_feed", "/ws", "/view"]
    }

@app.get("/view", response_class=HTMLResponse)
@app.get("/cctv", response_class=HTMLResponse)
def cctv_html_view():
    """Centered & enlarged responsive CCTV web view preserving 9:16 aspect ratio."""
    return HTMLResponse(content=HTML_VIEW_TEMPLATE)

@app.get("/api/tables")
def get_tables_status():
    """Real-time status of the tables (e.g., {"Middle_Table": "Occupied", ...})."""
    with state_lock:
        return app_state["tables"]

@app.get("/api/status")
def get_full_dashboard_status():
    """Full telemetry containing tables, person detections, and HVAC savings."""
    with state_lock:
        t_map = app_state["tables"]
        primary_keys = [k for k in ["Foreground_Table", "Middle_Table", "Side_Table"] if k in t_map]
        if not primary_keys:
            primary_keys = ["Table_1", "Table_2", "Table_3"]
        occupied_count = sum(1 for k in primary_keys if t_map.get(k) == "Occupied")

        return {
            "tables": app_state["tables"],
            "table_metadata": app_state["table_metadata"],
            "occupied_count": occupied_count,
            "total_tables": len(primary_keys),
            "occupancy_rate_pct": round((occupied_count / float(len(primary_keys))) * 100, 1),
            "total_persons_detected": app_state["total_persons"],
            "fps": app_state["fps"],
            "video_info": app_state["video_info"],
            "hvac_metrics": app_state["hvac_metrics"],
            "last_updated": app_state["last_updated"]
        }

@app.get("/video_feed")
def video_feed():
    """Live MJPEG CCTV stream with bounding boxes, center dots, and table ROIs."""
    def frame_gen():
        while True:
            frame_bytes = None
            with state_lock:
                frame_bytes = app_state["latest_jpeg_frame"]
            if frame_bytes is not None:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
            time.sleep(0.033)
    return StreamingResponse(frame_gen(), media_type="multipart/x-mixed-replace; boundary=frame")

# ==========================================
# 9. WEBSOCKET FOR REAL-TIME PUSH
# ==========================================
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connected_websockets.append(websocket)
    try:
        while True:
            with state_lock:
                t_map = app_state["tables"]
                primary_keys = [k for k in ["Foreground_Table", "Middle_Table", "Side_Table"] if k in t_map]
                if not primary_keys:
                    primary_keys = ["Table_1", "Table_2", "Table_3"]
                occupied_count = sum(1 for k in primary_keys if t_map.get(k) == "Occupied")

                payload = {
                    "tables": app_state["tables"],
                    "occupied_count": occupied_count,
                    "total_tables": len(primary_keys),
                    "total_persons": app_state["total_persons"],
                    "hvac_metrics": app_state["hvac_metrics"],
                    "fps": app_state["fps"],
                    "video_info": app_state["video_info"],
                    "timestamp": time.time()
                }
            await websocket.send_text(json.dumps(payload))
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        connected_websockets.remove(websocket)
    except Exception:
        if websocket in connected_websockets:
            connected_websockets.remove(websocket)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
