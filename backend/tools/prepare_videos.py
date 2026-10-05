"""
Make CCTV-like copies of the phone clips: 1280x720, 30 fps, H.264, no audio.

The originals (iPhone .MOV: HEVC 10-bit, 1920x1080, 60 fps) are ~10x more
expensive to decode, and three of them at once saturate a 16-core CPU before
YOLO even runs. The zone / queue configs point at the `*_720p.mp4` copies.
The originals are left untouched.

Needs an ffmpeg build with HEVC decoding and libx264 (e.g. the "full" builds
from gyan.dev or `brew install ffmpeg`).

    python tools/prepare_videos.py                  # convert the default clips
    python tools/prepare_videos.py --ffmpeg C:/ffmpeg/bin/ffmpeg.exe --force
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
VIDEOS_DIR = BACKEND_DIR / "data" / "videos"

# original -> converted copy (relative to data/videos)
CLIPS = {
    "zone/zoneA.MOV": "zone/zoneA_720p.mp4",
    "zone/zoneB.MOV": "zone/zoneB_720p.mp4",
    "queue/queue.MOV": "queue/queue_720p.mp4",
}


def convert(ffmpeg: str, src: Path, dst: Path) -> None:
    cmd = [
        ffmpeg, "-v", "error", "-y", "-i", str(src),
        "-map", "0:v:0", "-vf", "scale=1280:720,fps=30",
        "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
        "-an", "-movflags", "+faststart", str(dst),
    ]
    subprocess.run(cmd, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ffmpeg", default=shutil.which("ffmpeg"), help="ffmpeg executable (default: from PATH)")
    parser.add_argument("--force", action="store_true", help="overwrite existing converted copies")
    args = parser.parse_args()
    if not args.ffmpeg:
        raise SystemExit("ffmpeg not found; install it or pass --ffmpeg")

    for src_rel, dst_rel in CLIPS.items():
        src, dst = VIDEOS_DIR / src_rel, VIDEOS_DIR / dst_rel
        if not src.exists():
            print(f"skip {src_rel}: not found")
            continue
        if dst.exists() and not args.force:
            print(f"skip {dst_rel}: already exists (use --force to redo)")
            continue
        print(f"{src_rel} -> {dst_rel}")
        convert(args.ffmpeg, src, dst)
        print(f"  {src.stat().st_size / 1e6:.0f} MB -> {dst.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
