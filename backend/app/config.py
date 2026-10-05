"""
Runtime settings.

Every value can be overridden with an environment variable or a `backend/.env`
file (see `.env.example`). Relative paths are resolved against `backend/`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


def resolve_path(value: str) -> Path:
    """Relative paths are resolved against backend/."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else BACKEND_DIR / path


def _env_path(name: str, default: str) -> Path:
    return resolve_path(os.getenv(name) or default)


def _env_paths(name: str, default: str) -> list[Path]:
    """Comma-separated list of paths."""
    return [resolve_path(item.strip()) for item in (os.getenv(name) or default).split(",") if item.strip()]


def _env_float(name: str, default: float) -> float:
    return float(os.getenv(name) or default)


def _env_int(name: str, default: int) -> int:
    return int(os.getenv(name) or default)


@dataclass(frozen=True)
class Settings:
    host: str
    port: int

    # Inputs: one JSON per camera zone (camera source + tables), and the queue clips
    zone_configs: list[Path]
    queue_config: Path

    # Queue estimate
    queue_service_sec: float

    # Person detector
    yolo_model: Path
    yolo_device: str
    yolo_imgsz: int
    yolo_conf: float
    inference_interval_sec: float

    # Occupancy debounce
    dwell_sec: float
    clear_sec: float
    dropout_sec: float
    min_overlap: float

    # Density history (chart)
    history_bucket_sec: int
    history_buckets: int

    # Camera movement compensation (zones / queue clips with a reference_image)
    align_interval_sec: float

    # MJPEG stream
    stream_max_height: int
    stream_jpeg_quality: int
    stream_max_fps: float

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            host=os.getenv("BACKEND_HOST", "0.0.0.0"),
            port=_env_int("BACKEND_PORT", 8000),
            zone_configs=_env_paths("ZONE_CONFIGS", "config/zones/zone_a.json,config/zones/zone_b.json"),
            queue_config=_env_path("QUEUE_CONFIG", "config/queue_zones.json"),
            queue_service_sec=_env_float("QUEUE_SERVICE_SEC", 30.0),
            yolo_model=_env_path("YOLO_MODEL", "models/yolov8s.pt"),
            yolo_device=os.getenv("YOLO_DEVICE", "auto"),
            yolo_imgsz=_env_int("YOLO_IMGSZ", 480),
            yolo_conf=_env_float("YOLO_CONF", 0.18),
            inference_interval_sec=_env_float("INFERENCE_INTERVAL_SEC", 0.25),
            dwell_sec=_env_float("DWELL_SEC", 2.5),
            clear_sec=_env_float("CLEAR_SEC", 2.0),
            dropout_sec=_env_float("DROPOUT_SEC", 0.4),
            min_overlap=_env_float("MIN_OVERLAP", 0.20),
            history_bucket_sec=_env_int("HISTORY_BUCKET_SEC", 60),
            history_buckets=_env_int("HISTORY_BUCKETS", 12),
            align_interval_sec=_env_float("ALIGN_INTERVAL_SEC", 1.0),
            stream_max_height=_env_int("STREAM_MAX_HEIGHT", 800),
            stream_jpeg_quality=_env_int("STREAM_JPEG_QUALITY", 75),
            stream_max_fps=_env_float("STREAM_MAX_FPS", 30.0),
        )


settings = Settings.from_env()
