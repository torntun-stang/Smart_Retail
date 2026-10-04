"""
CCTV processing pipeline, run in two background threads:

- capture thread   : reads frames at native speed (video files loop in real time,
                     live streams reconnect on failure), draws the overlay and
                     encodes the MJPEG frame for /video_feed.
- inference thread : runs person detection on the latest frame every
                     INFERENCE_INTERVAL_SEC, updates table occupancy and history.

Intermediate frames reuse the last detection result, so playback stays smooth
even when inference is slower than the video frame rate.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Optional

import cv2
import numpy as np

from .config import Settings
from .detector import Detection, PersonDetector
from .history import DensityHistory
from .hvac import hvac_metrics
from .occupancy import OCCUPIED, OccupancyTracker, TableState, person_in_roi
from .render import annotate_frame
from .zones import Box, ZoneConfig

log = logging.getLogger(__name__)


def _is_live_source(source: str) -> bool:
    return source.isdigit() or "://" in source


class OccupancyPipeline:
    def __init__(self, settings: Settings, zone: ZoneConfig):
        self.settings = settings
        self.zone = zone
        self.tracker = OccupancyTracker(
            [t.id for t in zone.tables], settings.dwell_sec, settings.clear_sec, settings.dropout_sec
        )
        self.history = DensityHistory(settings.history_bucket_sec, settings.history_buckets)
        self.source_name = settings.cctv_source if _is_live_source(settings.cctv_source) \
            else os.path.basename(settings.cctv_source)

        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._roi_cache: dict[tuple[int, int], dict[str, Box]] = {}

        # capture -> inference
        self._frame: Optional[np.ndarray] = None
        self._frame_time = 0.0
        self._frame_seq = 0
        # inference -> capture / API
        self._detections: list[Detection] = []
        self._tables: dict[str, TableState] = {t.id: TableState() for t in zone.tables}
        self._updated_at: Optional[float] = None
        # capture -> API
        self._jpeg: Optional[bytes] = None
        self._jpeg_seq = 0
        self._fps = 0.0
        self._fps_window_start = 0.0
        self._fps_frames = 0
        self._info = {
            "source": self.source_name,
            "resolution": None,
            "native_fps": None,
            "model": None,
            "device": None,
            "detector_ready": False,
            "error": None,
        }

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        for target, name in ((self._capture_loop, "cctv-capture"), (self._inference_loop, "cctv-inference")):
            thread = threading.Thread(target=target, name=name, daemon=True)
            thread.start()
            self._threads.append(thread)

    def stop(self) -> None:
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout=3)

    # ------------------------------------------------------------------ public reads
    def latest_jpeg(self) -> tuple[int, Optional[bytes]]:
        with self._lock:
            return self._jpeg_seq, self._jpeg

    def table_statuses(self) -> dict[str, str]:
        with self._lock:
            return {tid: t.status for tid, t in self._tables.items()}

    def status(self) -> dict:
        with self._lock:
            tables = dict(self._tables)
            persons = len(self._detections)
            fps = self._fps
            info = dict(self._info)
            updated_at = self._updated_at

        total = len(self.zone.tables)
        occupied = sum(1 for t in tables.values() if t.status == OCCUPIED)
        return {
            "site": self.zone.to_dict(),
            "summary": {
                "total_tables": total,
                "occupied_tables": occupied,
                "empty_tables": total - occupied,
                "occupancy_pct": round(occupied / total * 100, 1) if total else 0.0,
                "persons_detected": persons,
            },
            "tables": [
                {
                    "id": t.id,
                    "name": t.name,
                    "label": t.label,
                    "seats": t.seats,
                    "map": t.map,
                    **tables[t.id].public(),
                }
                for t in self.zone.tables
            ],
            "history": self.history.snapshot(),
            "stream": {**info, "fps": fps},
            "thresholds": {"dwell_sec": self.settings.dwell_sec, "clear_sec": self.settings.clear_sec},
            "hvac": hvac_metrics(occupied, total),
            "updated_at": updated_at,
        }

    # ------------------------------------------------------------------ helpers
    def _rois_for(self, width: int, height: int) -> dict[str, Box]:
        key = (width, height)
        if key not in self._roi_cache:
            self._roi_cache[key] = self.zone.scaled_rois(width, height)
        return self._roi_cache[key]

    def _set_info(self, **values) -> None:
        with self._lock:
            self._info.update(values)

    # ------------------------------------------------------------------ capture thread
    def _open_capture(self) -> Optional[cv2.VideoCapture]:
        source = self.settings.cctv_source
        if not _is_live_source(source) and not os.path.exists(source):
            self._set_info(error=f"CCTV source not found: {source}")
            log.error("CCTV source not found: %s (set CCTV_SOURCE in backend/.env)", source)
            return None
        cap = cv2.VideoCapture(int(source) if source.isdigit() else source)
        if not cap.isOpened():
            self._set_info(error=f"Cannot open CCTV source: {self.source_name}")
            log.error("Cannot open CCTV source: %s", source)
            cap.release()
            return None
        self._set_info(error=None)
        log.info("Streaming from %s", source)
        return cap

    def _capture_loop(self) -> None:
        live = _is_live_source(self.settings.cctv_source)
        while not self._stop.is_set():
            cap = self._open_capture()
            if cap is None:
                self._stop.wait(3.0)
                continue
            try:
                if live:
                    self._play_live(cap)
                else:
                    self._play_file(cap)
            finally:
                cap.release()
            if live and not self._stop.is_set():
                self._set_info(error="Stream disconnected, reconnecting…")
                self._stop.wait(1.0)

    def _play_live(self, cap: cv2.VideoCapture) -> None:
        while not self._stop.is_set():
            ok, frame = cap.read()
            if not ok or frame is None:
                return
            self._publish_frame(frame)

    def _play_file(self, cap: cv2.VideoCapture) -> None:
        """Loop a recorded video, paced to its native frame rate.

        Frames are read sequentially and never seeked: seeking in long-GOP files
        (e.g. HEVC .MOV) re-decodes from the previous keyframe and can take seconds.
        When decoding is slower than real time the video simply plays slower.
        """
        native_fps = cap.get(cv2.CAP_PROP_FPS)
        if not 0 < native_fps <= 120:
            native_fps = 30.0
        frame_duration = 1.0 / native_fps
        self._set_info(native_fps=round(native_fps, 2))

        next_due = time.time()
        frames_since_rewind = 0
        while not self._stop.is_set():
            ok, frame = cap.read()
            if not ok or frame is None:
                if frames_since_rewind == 0:
                    self._set_info(error=f"Cannot read frames from {self.source_name}")
                    log.error("Cannot read frames from %s", self.settings.cctv_source)
                    self._stop.wait(3.0)
                    return
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)  # rewind to the first keyframe (cheap)
                frames_since_rewind = 0
                continue

            frames_since_rewind += 1
            self._publish_frame(frame)
            next_due += frame_duration
            delay = next_due - time.time()
            if delay > 0:
                time.sleep(delay)
            else:
                next_due = time.time()  # running behind: don't try to catch up

    def _publish_frame(self, frame: np.ndarray) -> None:
        now = time.time()
        h, w = frame.shape[:2]
        with self._lock:
            self._frame, self._frame_time = frame, now
            self._frame_seq += 1
            detections = self._detections
            tables = self._tables
            fps = self._fps

        occupied = sum(1 for t in tables.values() if t.status == OCCUPIED)
        annotated = annotate_frame(
            frame, self.zone, self._rois_for(w, h), tables, detections,
            max_height=self.settings.stream_max_height,
            source_name=self.source_name,
            fps=fps,
            hvac_reduction_pct=hvac_metrics(occupied, len(self.zone.tables))["power_reduction_pct"],
            dwell_sec=self.settings.dwell_sec,
            clear_sec=self.settings.clear_sec,
        )
        ok, buffer = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), self.settings.stream_jpeg_quality])
        if not ok:
            return

        with self._lock:
            self._jpeg = buffer.tobytes()
            self._jpeg_seq += 1
            self._fps = self._measure_fps(now)
            self._info["resolution"] = f"{w}x{h}"

    def _measure_fps(self, now: float) -> float:
        self._fps_frames += 1
        elapsed = now - self._fps_window_start
        if elapsed >= 1.0:
            fps = round(self._fps_frames / elapsed, 1) if self._fps_window_start else 0.0
            self._fps_window_start, self._fps_frames = now, 0
            return fps
        return self._fps

    # ------------------------------------------------------------------ inference thread
    def _inference_loop(self) -> None:
        detector = PersonDetector(self.settings)
        self._set_info(model=detector.name, device=str(detector.device), detector_ready=True)

        interval = self.settings.inference_interval_sec
        total = len(self.zone.tables)
        last_seq = -1
        while not self._stop.is_set():
            started = time.time()
            with self._lock:
                frame, frame_time, seq = self._frame, self._frame_time, self._frame_seq
            if frame is None or seq == last_seq:
                self._stop.wait(0.02)
                continue
            last_seq = seq

            try:
                detections = detector.detect(frame)
            except Exception:  # noqa: BLE001 - keep the pipeline alive on a bad frame
                log.exception("Person detection failed")
                detections = []

            h, w = frame.shape[:2]
            present = {
                tid: any(person_in_roi(d.bbox, roi, self.settings.min_overlap) for d in detections)
                for tid, roi in self._rois_for(w, h).items()
            }
            tables = self.tracker.update(present, frame_time)
            occupied = sum(1 for t in tables.values() if t.status == OCCUPIED)
            self.history.add(occupied / total * 100 if total else 0.0, frame_time)

            with self._lock:
                self._detections = detections
                self._tables = tables
                self._updated_at = time.time()

            self._stop.wait(max(0.0, interval - (time.time() - started)))
