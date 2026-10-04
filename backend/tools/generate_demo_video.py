"""
Sample CCTV Video Generator for Smart Space & Energy Optimizer PoC
-------------------------------------------------------------------
This script creates a 15-second 1280x720 30FPS looping video file at
data/videos/sample_cctv.mp4 simulating CCTV footage of 3 tables in a food court,
with people entering, occupying tables, and leaving.

Note: the "people" are drawn shapes, so YOLO will not detect them; the clip is
only useful for testing playback / streaming.

Usage (from backend/): python tools/generate_demo_video.py
"""

import cv2
import numpy as np
import os

DEFAULT_OUTPUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "videos", "sample_cctv.mp4")

def generate_sample_video(output_path=DEFAULT_OUTPUT, duration_sec=15, fps=30):
    print(f"[Video Generator] Generating {duration_sec}s demo CCTV video: {output_path}...")
    w, h = 1280, 720
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (w, h))

    total_frames = duration_sec * fps

    # Table layout of the synthetic scene (1280x720 pixels)
    tables = [
        {"name": "Table 1", "roi": [100, 150, 420, 520], "center": (260, 335)},
        {"name": "Table 2", "roi": [480, 150, 800, 520], "center": (640, 335)},
        {"name": "Table 3", "roi": [860, 150, 1180, 520], "center": (1020, 335)},
    ]

    for f in range(total_frames):
        # Background floor
        frame = np.full((h, w, 3), (240, 238, 235), dtype=np.uint8)

        # Draw tile grid
        for x in range(0, w, 60):
            cv2.line(frame, (x, 0), (x, h), (225, 220, 215), 1)
        for y in range(0, h, 60):
            cv2.line(frame, (0, y), (w, y), (225, 220, 215), 1)

        # Draw Physical Food Court Tables & Chairs
        for t_info in tables:
            rx1, ry1, rx2, ry2 = t_info["roi"]
            # Table top
            cv2.rectangle(frame, (rx1 + 30, ry1 + 40), (rx2 - 30, ry2 - 40), (160, 110, 70), -1)
            cv2.rectangle(frame, (rx1 + 30, ry1 + 40), (rx2 - 30, ry2 - 40), (120, 80, 45), 3)

            # Chairs
            cv2.circle(frame, (rx1 + 15, (ry1 + ry2) // 2), 22, (180, 140, 100), -1)
            cv2.circle(frame, (rx2 - 15, (ry1 + ry2) // 2), 22, (180, 140, 100), -1)
            cv2.circle(frame, ((rx1 + rx2) // 2, ry1 + 20), 22, (180, 140, 100), -1)
            cv2.circle(frame, ((rx1 + rx2) // 2, ry2 - 20), 22, (180, 140, 100), -1)

            cv2.putText(frame, t_info["name"], (rx1 + 80, (ry1 + ry2) // 2 + 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)

        # Simulation Timeline (in seconds):
        sec = (f / fps) % duration_sec

        # Person 1 visits Table 1 from sec 2 to 13
        if 2.0 <= sec <= 13.0:
            # Sit at Table 1 center
            p1_x, p1_y = 260, 310
            # Draw person (Torso and Head)
            cv2.circle(frame, (p1_x, p1_y), 32, (60, 60, 190), -1)
            cv2.circle(frame, (p1_x, p1_y - 45), 20, (210, 180, 140), -1)
            cv2.putText(frame, "Customer A", (p1_x - 45, p1_y + 55),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (40, 40, 40), 1)

        # Person 2 walks into Table 2 at sec 5 to 14
        if 5.0 <= sec <= 14.0:
            p2_x, p2_y = 640, 310
            cv2.circle(frame, (p2_x, p2_y), 32, (190, 80, 60), -1)
            cv2.circle(frame, (p2_x, p2_y - 45), 20, (210, 180, 140), -1)
            cv2.putText(frame, "Customer B", (p2_x - 45, p2_y + 55),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (40, 40, 40), 1)

        # Person 3 briefly walks through / sits at Table 3 from sec 8 to 11
        if 8.0 <= sec <= 11.5:
            p3_x, p3_y = 1020, 310
            cv2.circle(frame, (p3_x, p3_y), 32, (50, 150, 80), -1)
            cv2.circle(frame, (p3_x, p3_y - 45), 20, (210, 180, 140), -1)
            cv2.putText(frame, "Customer C", (p3_x - 45, p3_y + 55),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (40, 40, 40), 1)

        # CCTV timestamp and camera header
        time_str = f"CAM-04 FOOD COURT [LIVE] | FRAME: {f:04d} | T+{sec:.1f}s"
        cv2.rectangle(frame, (0, 0), (w, 35), (20, 20, 20), -1)
        cv2.putText(frame, time_str, (15, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

        out.write(frame)

    out.release()
    print(f"[Video Generator] Success! Generated '{output_path}' ({os.path.getsize(output_path)} bytes).")

if __name__ == "__main__":
    generate_sample_video()
