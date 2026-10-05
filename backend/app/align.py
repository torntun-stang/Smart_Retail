"""
Keeps ROIs on target when the camera moves (handheld demo clips, a bumped CCTV mount).

ROIs are drawn on a saved reference frame. For a live frame, ORB features are
matched against that reference and a similarity transform (shift + rotation +
uniform scale) is estimated with RANSAC; the ROIs are then mapped from the
reference into the live frame. When matching fails, the last good transform is
kept, so the ROIs never jump to garbage.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from .zones import Box

log = logging.getLogger(__name__)

WORK_WIDTH = 960      # features are computed on frames resized to this width
MAX_FEATURES = 1500
MAX_MATCHES = 300
MIN_INLIERS = 25


def _gray(image: np.ndarray) -> tuple[np.ndarray, float]:
    """Grayscale copy resized to WORK_WIDTH, and the scale factor used."""
    scale = WORK_WIDTH / image.shape[1]
    small = cv2.resize(image, (WORK_WIDTH, round(image.shape[0] * scale)), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), scale


class FrameAligner:
    def __init__(self, reference_path: Path):
        reference = cv2.imread(str(reference_path))
        if reference is None:
            raise FileNotFoundError(f"Reference image not found: {reference_path}")
        self.reference_size = (reference.shape[1], reference.shape[0])
        self._orb = cv2.ORB_create(MAX_FEATURES)
        self._matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        gray, self._ref_scale = _gray(reference)
        self._ref_kp, self._ref_desc = self._orb.detectAndCompute(gray, None)
        # reference px -> live px; identity until the first successful match
        self._ref_to_live = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
        self.last_ok = False

    def update(self, frame: np.ndarray) -> bool:
        """Re-estimate the reference -> live transform from `frame`. Returns True on success."""
        gray, live_scale = _gray(frame)
        kp, desc = self._orb.detectAndCompute(gray, None)
        self.last_ok = False
        if desc is None or self._ref_desc is None or len(kp) < MIN_INLIERS:
            return False
        matches = sorted(self._matcher.match(self._ref_desc, desc), key=lambda m: m.distance)[:MAX_MATCHES]
        if len(matches) < MIN_INLIERS:
            return False
        src = np.float32([self._ref_kp[m.queryIdx].pt for m in matches]) / self._ref_scale
        dst = np.float32([kp[m.trainIdx].pt for m in matches]) / live_scale
        matrix, inliers = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=6.0)
        if matrix is None or inliers is None or int(inliers.sum()) < MIN_INLIERS:
            return False
        self._ref_to_live = matrix
        self.last_ok = True
        return True

    def map_box(self, box: Box, frame_size: tuple[int, int]) -> Box:
        """Map a reference-frame box into live-frame pixels (axis-aligned bounds, clipped to the frame)."""
        x1, y1, x2, y2 = box
        corners = np.float32([[x1, y1], [x2, y1], [x2, y2], [x1, y2]]).reshape(-1, 1, 2)
        pts = cv2.transform(corners, self._ref_to_live).reshape(-1, 2)
        w, h = frame_size
        return (
            int(max(0, pts[:, 0].min())), int(max(0, pts[:, 1].min())),
            int(min(w, pts[:, 0].max())), int(min(h, pts[:, 1].max())),
        )


def load_aligner(reference_path: Optional[Path]) -> Optional[FrameAligner]:
    if reference_path is None:
        return None
    try:
        return FrameAligner(reference_path)
    except Exception as err:  # noqa: BLE001 - fall back to fixed ROIs
        log.warning("ROI alignment disabled (%s)", err)
        return None
