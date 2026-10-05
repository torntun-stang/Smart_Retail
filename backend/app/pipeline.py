"""
CCTV processing pipeline for one camera zone, run in two background threads:

- capture thread   : reads frames at native speed (video files loop in real time,
                     live streams reconnect on failure), draws the overlay and
                     encodes the MJPEG frame for /video_feed.
- inference thread : runs person detection on the latest frame every
                     INFERENCE_INTERVAL_SEC, updates table occupancy and history.

Intermediate frames reuse the last detection result, so playback stays smooth
even when inference is slower than the video frame rate. When the zone has a
reference image, the inference thread also re-aligns the table ROIs to the
current camera view every ALIGN_INTERVAL_SEC (see align.py).
"""

from __future__ import annotations

import logging
import math
import os
import threading
import time
from typing import Optional

import cv2
import numpy as np

from .align import load_aligner
from .config import Settings
from .detector import Detection, SharedPersonDetector
from .history import DensityHistory
from .hvac import hvac_metrics
from .occupancy import OCCUPIED, OccupancyTracker, TableState, assign_people
from .render import annotate_frame
from .zones import Box, ZoneConfig

log = logging.getLogger(__name__)


def _is_live_source(source: str) -> bool:
    return source.isdigit() or "://" in source


def frame_step(native_fps: float, max_fps: float) -> int:
    """How many source frames to advance per published frame, to cap the stream at `max_fps`."""
    return max(1, math.ceil(native_fps / max_fps - 1e-6)) if max_fps > 0 else 1


class OccupancyPipeline:
    def __init__(self, settings: Settings, zone: ZoneConfig, detector: SharedPersonDetector):
        self.settings = settings
        self.zone = zone
        self.detector = detector
        self.source = zone.source
        self.tracker = OccupancyTracker(
            [t.id for t in zone.tables], settings.dwell_sec, settings.clear_sec, settings.dropout_sec
        )
        self.history = DensityHistory(settings.history_bucket_sec, settings.history_buckets)
        self.source_name = self.source if _is_live_source(self.source) else os.path.basename(self.source)
        self.aligner = load_aligner(zone.reference_image)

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
        self._live_rois: Optional[dict[str, Box]] = None  # ROIs re-aligned to the current camera view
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
            "roi_tracking": "on" if self.aligner else "off",
            "error": None,
        }

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        for target, name in ((self._capture_loop, "capture"), (self._inference_loop, "inference")):
            thread = threading.Thread(target=target, name=f"zone-{self.zone.id}-{name}", daemon=True)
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
        total_seats = sum(t.seats or 0 for t in self.zone.tables)
        seats_taken = sum(tables[t.id].seats_taken(t.seats) for t in self.zone.tables)
        return {
            "site": self.zone.to_dict(),
            "summary": {
                "total_tables": total,
                "occupied_tables": occupied,
                "empty_tables": total - occupied,
                "occupancy_pct": round(occupied / total * 100, 1) if total else 0.0,
                "total_seats": total_seats,
                "free_seats": total_seats - seats_taken,
                "persons_detected": persons,
            },
            "tables": [
                {
                    "id": t.id,
                    "name": t.name,
                    "label": t.label,
                    "seats": t.seats,
                    "map": t.map,
                    **tables[t.id].public(t.seats),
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
        """Fixed ROIs rescaled to the live frame size (used until/unless alignment runs)."""
        key = (width, height)
        if key not in self._roi_cache:
            self._roi_cache[key] = self.zone.scaled_rois(width, height)
        return self._roi_cache[key]

    def _aligned_rois(self, width: int, height: int) -> dict[str, Box]:
        ref_w, ref_h = self.aligner.reference_size
        return {
            tid: self.aligner.map_box(roi, (width, height))
            for tid, roi in self.zone.scaled_rois(ref_w, ref_h).items()
        }

    def _set_info(self, **values) -> None:
        with self._lock:
            self._info.update(values)

    # ------------------------------------------------------------------ capture thread
    def _open_capture(self) -> Optional[cv2.VideoCapture]:
        source = self.source
        if not _is_live_source(source) and not os.path.exists(source):
            self._set_info(error=f"CCTV source not found: {source}")
            log.error("Zone %s: CCTV source not found: %s (check \"source\" in its zone config)", self.zone.id, source)
            return None
        cap = cv2.VideoCapture(int(source) if source.isdigit() else source)
        if not cap.isOpened():
            self._set_info(error=f"Cannot open CCTV source: {self.source_name}")
            log.error("Zone %s: cannot open CCTV source: %s", self.zone.id, source)
            cap.release()
            return None
        self._set_info(error=None)
        log.info("Zone %s streaming from %s", self.zone.id, source)
        return cap

    def _capture_loop(self) -> None:
        live = _is_live_source(self.source)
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
        High frame-rate files (e.g. 60 fps phone clips) publish every Nth frame so the
        stream stays at STREAM_MAX_FPS; skipped frames are only grabbed, not converted.
        When decoding is slower than real time the video simply plays slower.
        """
        native_fps = cap.get(cv2.CAP_PROP_FPS)
        if not 0 < native_fps <= 240:
            native_fps = 30.0
        step = frame_step(native_fps, self.settings.stream_max_fps)
        frame_duration = step / native_fps
        self._set_info(native_fps=round(native_fps, 2))

        next_due = time.time()
        frames_since_rewind = 0
        while not self._stop.is_set():
            ok, frame = cap.read()
            for _ in range(step - 1):
                ok = ok and cap.grab()
            if not ok or frame is None:
                if frames_since_rewind == 0:
                    self._set_info(error=f"Cannot read frames from {self.source_name}")
                    log.error("Zone %s: cannot read frames from %s", self.zone.id, self.source)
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
            rois = self._live_rois

        occupied = sum(1 for t in tables.values() if t.status == OCCUPIED)
        annotated = annotate_frame(
            frame, self.zone, rois or self._rois_for(w, h), tables, detections,
            max_height=self.settings.stream_max_height,
            source_name=f"ZONE {self.zone.id} | {self.source_name}",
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
        loaded = self.detector.load()
        self._set_info(model=loaded.name, device=str(loaded.device), detector_ready=True)

        interval = self.settings.inference_interval_sec
        total = len(self.zone.tables)
        last_seq = -1
        last_align = 0.0
        rois: Optional[dict[str, Box]] = None
        while not self._stop.is_set():
            started = time.time()
            with self._lock:
                frame, frame_time, seq = self._frame, self._frame_time, self._frame_seq
            if frame is None or seq == last_seq:
                self._stop.wait(0.02)
                continue
            last_seq = seq
            h, w = frame.shape[:2]

            if self.aligner and (rois is None or started - last_align >= self.settings.align_interval_sec):
                try:
                    self.aligner.update(frame)
                except Exception:  # noqa: BLE001 - keep the previous ROIs on a bad frame
                    log.exception("Zone %s: ROI alignment failed", self.zone.id)
                rois = self._aligned_rois(w, h)
                last_align = started
                self._set_info(roi_tracking="on" if self.aligner.last_ok else "holding")
            elif not self.aligner:
                rois = self._rois_for(w, h)

            try:
                detections = self.detector.detect(frame)
            except Exception:  # noqa: BLE001 - keep the pipeline alive on a bad frame
                log.exception("Zone %s: person detection failed", self.zone.id)
                detections = []

            people = assign_people([d.bbox for d in detections], rois)
            tables = self.tracker.update(people, frame_time)
            occupied = sum(1 for t in tables.values() if t.status == OCCUPIED)
            self.history.add(occupied / total * 100 if total else 0.0, frame_time)

            with self._lock:
                self._detections = detections
                self._tables = tables
                self._live_rois = rois if self.aligner else None
                self._updated_at = time.time()

            self._stop.wait(max(0.0, interval - (time.time() - started)))
