"""
Queue analysis from recorded CCTV clips.

Each clip in `config/queue_zones.json` has a queue zone (ROI). Every detected
person whose box center falls inside the zone counts as standing in the queue.
The raw count is smoothed (median of the last few samples) to ignore detector
flicker, and the estimated wait is `queue length x QUEUE_SERVICE_SEC`.

One clip plays at a time (looped at its native frame rate); the dashboard
switches clips through `QueuePipeline.select()`. Like the table pipeline it runs
a capture thread (video + overlay + MJPEG) and an inference thread (detection),
and a clip with a `reference_image` keeps its queue zone aligned to camera movement.
"""

from __future__ import annotations

import json
import logging
import statistics
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from .align import FrameAligner, load_aligner
from .config import Settings, resolve_path
from .detector import Detection, SharedPersonDetector
from .pipeline import frame_step
from .zones import Box

log = logging.getLogger(__name__)

SMOOTHING_SAMPLES = 5
HISTORY_POINTS = 60  # one point per second
# (max queue length, level key) - first match wins
LEVELS = ((3, "short"), (7, "medium"), (10**6, "long"))

FONT = cv2.FONT_HERSHEY_SIMPLEX
QUEUE_COLOR = (50, 50, 235)     # BGR crimson
OTHER_COLOR = (170, 170, 170)   # people outside the queue zone


@dataclass(frozen=True)
class QueueVideo:
    id: str
    label: str
    path: Path
    roi: Box                       # in `frame_size` pixels
    frame_size: tuple[int, int]
    reference_image: Optional[Path] = None
    tab: Optional[str] = None      # short name for the dashboard tab (default: id)

    def scaled_roi(self, width: int, height: int) -> Box:
        sx, sy = width / self.frame_size[0], height / self.frame_size[1]
        x1, y1, x2, y2 = self.roi
        return int(x1 * sx), int(y1 * sy), int(x2 * sx), int(y2 * sy)


def load_queue_config(path: Path) -> list[QueueVideo]:
    """`frame_size` may be set per clip; the top-level value is the default."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    default_size = data.get("frame_size", (720, 480))
    videos = []
    for item in data["queues"]:
        reference = item.get("reference_image")
        videos.append(QueueVideo(
            id=item["id"],
            label=item.get("label", item["id"]),
            path=resolve_path(item["file"]),
            roi=tuple(int(v) for v in item["roi"]),  # type: ignore[arg-type]
            frame_size=tuple(int(v) for v in item.get("frame_size", default_size)),  # type: ignore[arg-type]
            reference_image=resolve_path(reference) if reference else None,
            tab=item.get("tab"),
        ))
    if not videos:
        raise ValueError(f"{path} defines no queues")
    return videos


def queue_level(length: int) -> str:
    return next(level for limit, level in LEVELS if length <= limit)


def _scale(box: Box, s: float) -> Box:
    return round(box[0] * s), round(box[1] * s), round(box[2] * s), round(box[3] * s)


def center_in_roi(bbox: Box, roi: Box) -> bool:
    cx, cy = (bbox[0] + bbox[2]) // 2, (bbox[1] + bbox[3]) // 2
    return roi[0] <= cx <= roi[2] and roi[1] <= cy <= roi[3]


class QueuePipeline:
    def __init__(self, settings: Settings, videos: list[QueueVideo], detector: SharedPersonDetector):
        self.settings = settings
        self.detector = detector
        self.videos = {v.id: v for v in videos}
        self._order = [v.id for v in videos]

        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

        self._active = self._order[0]
        self._generation = 0  # bumped on every switch so stale detections are dropped

        # capture -> inference
        self._frame: Optional[np.ndarray] = None
        self._frame_seq = 0
        self._frame_generation = 0
        # inference -> capture / API
        self._detections: list[Detection] = []
        self._roi: Optional[Box] = None  # queue zone in live-frame pixels, re-aligned to the camera
        self._samples: deque[int] = deque(maxlen=SMOOTHING_SAMPLES)
        self._length = 0
        self._persons = 0
        self._history: deque[tuple[float, int]] = deque(maxlen=HISTORY_POINTS)
        self._last_history_ts = 0.0
        self._peak = 0
        self._updated_at: Optional[float] = None
        # capture -> API
        self._jpeg: Optional[bytes] = None
        self._jpeg_seq = 0
        self._error: Optional[str] = None
        self._resolution: Optional[str] = None
        self._detector_ready = False
        # inference thread only
        self._aligners: dict[str, Optional[FrameAligner]] = {}
        self._aligned_for: Optional[str] = None
        self._last_align = 0.0

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        for target, name in ((self._capture_loop, "queue-capture"), (self._inference_loop, "queue-inference")):
            thread = threading.Thread(target=target, name=name, daemon=True)
            thread.start()
            self._threads.append(thread)

    def stop(self) -> None:
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout=3)

    def select(self, video_id: str) -> bool:
        """Switch the active clip. Returns False for an unknown id."""
        if video_id not in self.videos:
            return False
        with self._lock:
            if video_id != self._active:
                self._active = video_id
                self._generation += 1
                self._detections = []
                self._roi = None
                self._resolution = None
                self._samples.clear()
                self._history.clear()
                self._last_history_ts = 0.0
                self._length = self._persons = self._peak = 0
                self._updated_at = None
        return True

    # ------------------------------------------------------------------ public reads
    def latest_jpeg(self) -> tuple[int, Optional[bytes]]:
        with self._lock:
            return self._jpeg_seq, self._jpeg

    def status(self) -> dict:
        with self._lock:
            active = self.videos[self._active]
            length, persons, peak = self._length, self._persons, self._peak
            history = [{"t": round(ts, 1), "length": n} for ts, n in self._history]
            updated_at, error, ready = self._updated_at, self._error, self._detector_ready
            resolution = self._resolution
        service_sec = self.settings.queue_service_sec
        return {
            "active": active.id,
            "label": active.label,
            "videos": [{"id": v.id, "label": v.label, "tab": v.tab or v.id} for v in self.videos.values()],
            "resolution": resolution,
            "length": length,
            "persons_detected": persons,
            "peak_length": peak,
            "level": queue_level(length),
            "wait_sec": round(length * service_sec),
            "service_sec": service_sec,
            "history": history,
            "detector_ready": ready,
            "error": error,
            "updated_at": updated_at,
        }

    # ------------------------------------------------------------------ capture thread
    def _capture_loop(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                video, generation = self.videos[self._active], self._generation
            if not video.path.exists():
                self._set_error(f"Queue video not found: {video.path.name}")
                self._stop.wait(2.0)
                continue
            cap = cv2.VideoCapture(str(video.path))
            if not cap.isOpened():
                self._set_error(f"Cannot open queue video: {video.path.name}")
                cap.release()
                self._stop.wait(2.0)
                continue
            self._set_error(None)
            try:
                self._play(cap, video, generation)
            finally:
                cap.release()

    def _play(self, cap: cv2.VideoCapture, video: QueueVideo, generation: int) -> None:
        """Loop one clip at its native frame rate until another clip is selected."""
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not 0 < fps <= 240:
            fps = 30.0
        step = frame_step(fps, self.settings.stream_max_fps)
        frame_duration = step / fps
        next_due = time.time()
        frames_since_rewind = 0
        while not self._stop.is_set():
            with self._lock:
                if self._generation != generation:
                    return
            ok, frame = cap.read()
            for _ in range(step - 1):
                ok = ok and cap.grab()
            if not ok or frame is None:
                if frames_since_rewind == 0:
                    self._set_error(f"Cannot read frames from {video.path.name}")
                    self._stop.wait(2.0)
                    return
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                frames_since_rewind = 0
                continue
            frames_since_rewind += 1
            self._publish_frame(frame, video, generation)
            next_due += frame_duration
            delay = next_due - time.time()
            if delay > 0:
                time.sleep(delay)
            else:
                next_due = time.time()

    def _publish_frame(self, frame: np.ndarray, video: QueueVideo, generation: int) -> None:
        h, w = frame.shape[:2]
        with self._lock:
            self._frame, self._frame_generation = frame, generation
            self._frame_seq += 1
            detections = self._detections
            length = self._length
            roi = self._roi or video.scaled_roi(w, h)

        # Draw on a stream-sized copy: cheaper than drawing on (and encoding) a 1080p frame
        s = min(1.0, self.settings.stream_max_height / h)
        out = cv2.resize(frame, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else frame.copy()
        annotated = self._draw(out, _scale(roi, s), [_scale(d.bbox, s) for d in detections], length)
        ok, buffer = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), self.settings.stream_jpeg_quality])
        if ok:
            with self._lock:
                if self._generation == generation:
                    self._jpeg = buffer.tobytes()
                    self._jpeg_seq += 1
                    self._resolution = f"{w}x{h}"

    @staticmethod
    def _draw(frame: np.ndarray, roi: Box, boxes: list[Box], length: int) -> np.ndarray:
        line = max(1, round(frame.shape[0] / 240))
        overlay = frame.copy()
        cv2.rectangle(overlay, roi[:2], roi[2:], QUEUE_COLOR, -1)
        cv2.addWeighted(overlay, 0.12, frame, 0.88, 0, dst=frame)
        cv2.rectangle(frame, roi[:2], roi[2:], QUEUE_COLOR, line, cv2.LINE_AA)
        for box in boxes:
            inside = center_in_roi(box, roi)
            cv2.rectangle(frame, box[:2], box[2:], QUEUE_COLOR if inside else OTHER_COLOR, line, cv2.LINE_AA)

        banner = f"QUEUE: {length} people"
        scale = frame.shape[0] / 600
        (tw, th), _ = cv2.getTextSize(banner, FONT, scale, 2)
        cv2.rectangle(frame, (0, 0), (tw + 20, th + 18), (20, 20, 20), -1)
        cv2.putText(frame, banner, (10, th + 8), FONT, scale, (255, 255, 255), 2, cv2.LINE_AA)
        return frame

    # ------------------------------------------------------------------ inference thread
    def _aligner_for(self, video: QueueVideo) -> Optional[FrameAligner]:
        if video.id not in self._aligners:
            self._aligners[video.id] = load_aligner(video.reference_image)
        return self._aligners[video.id]

    def _live_roi(self, video: QueueVideo, frame: np.ndarray, now: float) -> Box:
        """Queue zone in this frame's pixels, re-aligned to the camera at most every ALIGN_INTERVAL_SEC."""
        h, w = frame.shape[:2]
        aligner = self._aligner_for(video)
        if aligner is None:
            return video.scaled_roi(w, h)
        if self._aligned_for != video.id or now - self._last_align >= self.settings.align_interval_sec:
            try:
                aligner.update(frame)
            except Exception:  # noqa: BLE001 - keep the previous zone on a bad frame
                log.exception("Queue zone alignment failed")
            self._aligned_for, self._last_align = video.id, now
        return aligner.map_box(video.scaled_roi(*aligner.reference_size), (w, h))

    def _inference_loop(self) -> None:
        self.detector.load()
        with self._lock:
            self._detector_ready = True

        interval = self.settings.inference_interval_sec
        last_seq = -1
        while not self._stop.is_set():
            started = time.time()
            with self._lock:
                frame, seq, generation = self._frame, self._frame_seq, self._frame_generation
                video = self.videos[self._active]
                stale = generation != self._generation
            if frame is None or seq == last_seq or stale:
                self._stop.wait(0.02)
                continue
            last_seq = seq

            roi = self._live_roi(video, frame, started)
            try:
                detections = self.detector.detect(frame)
            except Exception:  # noqa: BLE001 - keep the pipeline alive on a bad frame
                log.exception("Queue person detection failed")
                detections = []
            count = sum(1 for d in detections if center_in_roi(d.bbox, roi))

            now = time.time()
            with self._lock:
                if generation == self._generation:  # drop results from a clip we already left
                    self._detections = detections
                    self._roi = roi
                    self._samples.append(count)
                    self._length = round(statistics.median(self._samples))
                    self._persons = len(detections)
                    self._peak = max(self._peak, self._length)
                    self._updated_at = now
                    if now - self._last_history_ts >= 1.0:
                        self._history.append((now, self._length))
                        self._last_history_ts = now

            self._stop.wait(max(0.0, interval - (time.time() - started)))

    def _set_error(self, message: Optional[str]) -> None:
        with self._lock:
            self._error = message
