"""
Build config/queue_zones.json from the Collective Activity annotations.

For each queue video, the queue zone is the area covered by the people annotated
as "queueing" (activity label 4): the 3rd-97th percentile of their box corners,
padded by a small margin. Only needs the standard library.

Entries that are not dataset clips (e.g. the store's own `queue` camera) are kept
as they are, ahead of the dataset clips.

    python tools/build_queue_zones.py --annotations ../../ActivityDataset
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
FRAME_SIZE = (720, 480)
QUEUEING = "4"
PAD = 0.04  # fraction of the frame added around the zone

# video id -> human label shown on the dashboard
VIDEOS = {
    "seq10": "คิวหน้าเคาน์เตอร์ (seq10)",
    "seq25": "คิวร้านกาแฟ 1 (seq25)",
    "seq26": "คิวร้านกาแฟ 2 (seq26)",
    "seq27": "คิวกลางแจ้งแถวยาว (seq27)",
    "seq39": "คิวหน้าร้านค้า (seq39)",
    "seq40": "คิวริมน้ำ (seq40)",
    "seq41": "คิวในล็อบบี้ (seq41)",
}


def percentile(values: list[int], q: float) -> int:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))]


def zone_for(annotations: Path) -> list[int]:
    x1s, y1s, x2s, y2s = [], [], [], []
    for line in annotations.read_text().splitlines():
        cols = line.split()
        if len(cols) < 7 or cols[5] != QUEUEING:
            continue
        x, y, w, h = (int(v) for v in cols[1:5])
        x1s.append(x), y1s.append(y), x2s.append(x + w), y2s.append(y + h)
    if not x1s:
        raise SystemExit(f"no queueing boxes in {annotations}")
    fw, fh = FRAME_SIZE
    px, py = round(fw * PAD), round(fh * PAD)
    return [
        max(0, percentile(x1s, 0.03) - px),
        max(0, percentile(y1s, 0.03) - py),
        min(fw, percentile(x2s, 0.97) + px),
        min(fh, percentile(y2s, 0.97) + py),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True, help="ActivityDataset folder (contains seqNN/annotations.txt)")
    parser.add_argument("--out", type=Path, default=BACKEND_DIR / "config" / "queue_zones.json")
    args = parser.parse_args()

    queues = [
        {
            "id": vid,
            "label": label,
            "file": f"data/videos/queue/{vid}.mp4",
            "roi": zone_for(args.annotations / vid / "annotations.txt"),
        }
        for vid, label in VIDEOS.items()
    ]
    kept = []
    if args.out.exists():
        existing = json.loads(args.out.read_text(encoding="utf-8"))
        kept = [q for q in existing.get("queues", []) if q["id"] not in VIDEOS]
    config = {"frame_size": list(FRAME_SIZE), "queues": kept + queues}
    args.out.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    for q in queues:
        print(f"  {q['id']}: roi={q['roi']}")


if __name__ == "__main__":
    main()
