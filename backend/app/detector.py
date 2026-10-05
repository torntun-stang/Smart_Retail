"""
Person detector: YOLOv8 (COCO class 0 "person"), with an OpenCV HOG fallback
when ultralytics / the model weights are unavailable.

All pipelines (zones + queue) share one SharedPersonDetector: the model is
loaded once and calls are serialized, which keeps memory flat and stops the
pipelines from fighting over CPU threads.
"""

from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass

# Let idle OpenMP worker threads sleep instead of spinning. With several pipeline
# threads calling torch, spinning workers burned ~2x the CPU for the same
# throughput. Must be set before torch is imported (it is imported lazily below).
os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE")

import cv2
import numpy as np

from .config import Settings
from .zones import Box

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Detection:
    bbox: Box
    conf: float

    @property
    def center(self) -> tuple[int, int]:
        x1, y1, x2, y2 = self.bbox
        return (x1 + x2) // 2, (y1 + y2) // 2


def resolve_device(requested: str) -> str:
    """`auto` picks a CUDA GPU, then Apple Silicon GPU (mps), then CPU."""
    if requested and requested != "auto":
        return requested
    try:
        import torch
    except ImportError:
        return "cpu"
    if torch.cuda.is_available():
        return "0"
    if torch.backends.mps.is_available():
        return "mps"
    # Leave cores for OpenCV video decoding
    torch.set_num_threads(max(1, min(4, (os.cpu_count() or 4) // 2)))
    return "cpu"


class PersonDetector:
    def __init__(self, settings: Settings):
        self.conf = settings.yolo_conf
        self.imgsz = settings.yolo_imgsz
        self.device = resolve_device(settings.yolo_device)
        self.model = None
        self.hog = None
        self.name = "none"

        try:
            from ultralytics import YOLO

            # Missing official weights (e.g. yolov8s.pt) are downloaded to this path automatically
            settings.yolo_model.parent.mkdir(parents=True, exist_ok=True)
            self.model = YOLO(str(settings.yolo_model))
            self.name = settings.yolo_model.name
            log.info("Loaded %s (device=%s, imgsz=%d)", self.name, self.device, self.imgsz)
        except Exception as err:  # noqa: BLE001 - any failure falls back to HOG
            log.warning("YOLO unavailable (%s); falling back to OpenCV HOG person detector", err)
            self.hog = cv2.HOGDescriptor()
            self.hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
            self.name = "opencv-hog"
            self.device = "cpu"

    def detect(self, frame: np.ndarray) -> list[Detection]:
        if self.model is not None:
            return self._detect_yolo(frame)
        if self.hog is not None:
            return self._detect_hog(frame)
        return []

    def _detect_yolo(self, frame: np.ndarray) -> list[Detection]:
        results = self.model(
            frame, classes=[0], conf=self.conf, imgsz=self.imgsz, device=self.device, verbose=False
        )
        detections = []
        for r in results:
            for box in r.boxes:
                x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
                detections.append(Detection((x1, y1, x2, y2), float(box.conf[0])))
        return detections

    def _detect_hog(self, frame: np.ndarray) -> list[Detection]:
        h, w = frame.shape[:2]
        scale = 800.0 / h
        small = cv2.resize(frame, (int(w * scale), 800))
        boxes, weights = self.hog.detectMultiScale(small, winStride=(8, 8), padding=(8, 8), scale=1.05)
        detections = []
        for (bx, by, bw, bh), weight in zip(boxes, weights):
            if float(weight) > 0.04:
                bbox = (int(bx / scale), int(by / scale), int((bx + bw) / scale), int((by + bh) / scale))
                detections.append(Detection(bbox, round(float(weight), 2)))
        return detections


class SharedPersonDetector:
    """Lazily loads one PersonDetector and serializes detect() calls across threads."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._load_lock = threading.Lock()
        self._run_lock = threading.Lock()
        self._detector: PersonDetector | None = None

    def load(self) -> PersonDetector:
        with self._load_lock:
            if self._detector is None:
                self._detector = PersonDetector(self._settings)
            return self._detector

    def detect(self, frame: np.ndarray) -> list[Detection]:
        detector = self.load()
        with self._run_lock:
            return detector.detect(frame)
