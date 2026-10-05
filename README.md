# SmartSeat AI — Smart Retail Zone Occupancy

ระบบตรวจจับการใช้งานโต๊ะจากกล้อง CCTV ด้วย **YOLOv8** แล้วแสดงผลแบบเรียลไทม์บนแดชบอร์ด แยกตามโซน (กล้องละโซน: **โซน A**, **โซน B**):
จำนวนโต๊ะว่าง, ความหนาแน่น, แผนผังที่นั่ง, กราฟความหนาแน่นตามช่วงเวลา และภาพจากกล้องที่วาดกรอบโต๊ะ (ว่าง / ไม่ว่าง)
พร้อมการ์ด **คิวหน้าร้าน** ที่นับคนต่อแถวและประมาณเวลารอจากกล้องหน้าเคาน์เตอร์

- **Backend** — FastAPI + OpenCV + Ultralytics YOLOv8 (`backend/`)
- **Frontend** — React 19 + Vite 8 (`frontend/`)

---

## สารบัญ

1. [ภาพรวมระบบ](#ภาพรวมระบบ)
2. [โครงสร้างโปรเจกต์](#โครงสร้างโปรเจกต์)
3. [ความต้องการของระบบ (Requirements)](#ความต้องการของระบบ-requirements)
4. [การติดตั้ง](#การติดตั้ง)
5. [การรัน](#การรัน)
6. [การตั้งค่า (backend/.env)](#การตั้งค่า-backendenv)
7. [ปรับกรอบโต๊ะ / เพิ่มโต๊ะ](#ปรับกรอบโต๊ะ--เพิ่มโต๊ะ)
8. [หน้าเว็บแสดงอะไรบ้าง](#หน้าเว็บแสดงอะไรบ้าง)
9. [API](#api)
10. [หลักการทำงาน](#หลักการทำงาน)
11. [แก้ปัญหาเบื้องต้น](#แก้ปัญหาเบื้องต้น)

---

## ภาพรวมระบบ

```
 กล้องโซน A   กล้องโซน B   กล้องคิวหน้าร้าน   (ไฟล์วิดีโอ / RTSP / เว็บแคม)
      │            │              │
      ▼            ▼              ▼
 backend/  ─ FastAPI + OpenCV + YOLOv8 (โมเดลเดียว ใช้ร่วมกันทุกกล้อง) ─────────────
   ต่อ 1 กล้อง:
   capture thread    อ่านเฟรม → วาดกรอบโต๊ะ/คน → เข้ารหัส JPEG ──►  GET /video_feed?zone=A|B, /queue_feed
   inference thread  ขยับกรอบตามกล้อง (ถ้ามีภาพอ้างอิง) → ตรวจจับคน → เทียบกับกรอบ (ROI)
                     → debounce → เก็บประวัติความหนาแน่น / ความยาวคิว
        │
        │  GET /api/status  ·  WebSocket /ws (ส่งข้อมูลทุก 0.5 วินาที)
        ▼
 frontend/ ─ React + Vite  (http://localhost:5173) ─────────────────────────────
   ภาพรวม (โต๊ะว่างแต่ละโซน + คิว) · โซน A · โซน B · คิวหน้าร้าน
```

ตอน dev หน้าเว็บเรียก `/api`, `/ws`, `/video_feed` ผ่าน proxy ของ Vite ไปที่ backend
จึงไม่ต้องแก้ URL และเปิดดูจากมือถือในวง LAN เดียวกันได้ (`http://<IP เครื่อง>:5173`)

---

## โครงสร้างโปรเจกต์

```
Smart_Retail/
├── README.md
├── package.json                 # npm run dev = รัน backend + frontend พร้อมกัน
├── scripts/
│   ├── run-backend.mjs          # ตัวเรียก backend (ใช้ backend/.venv อัตโนมัติ)
│   └── start_all.bat            # Windows: ดับเบิลคลิกเพื่อเปิด 2 หน้าต่าง
│
├── backend/
│   ├── run.py                   # จุดเริ่มรันเซิร์ฟเวอร์: python run.py
│   ├── requirements.txt         # Python dependencies
│   ├── .env.example             # ตัวอย่างค่าตั้ง (คัดลอกเป็น .env)
│   ├── app/
│   │   ├── main.py              # FastAPI app + endpoints
│   │   ├── config.py            # อ่านค่าจาก env / .env
│   │   ├── pipeline.py          # ต่อ 1 โซน: thread อ่านวิดีโอ + thread ตรวจจับ
│   │   ├── queueing.py          # กล้องคิว: นับคนในโซนคิว + เวลารอ
│   │   ├── align.py             # ขยับกรอบโต๊ะ/โซนคิวตามกล้องที่เลื่อน (ORB + RANSAC)
│   │   ├── detector.py          # YOLOv8 ใช้ร่วมทุกกล้อง (fallback: OpenCV HOG)
│   │   ├── occupancy.py         # เช็กคนในกรอบโต๊ะ + debounce
│   │   ├── history.py           # ความหนาแน่นเฉลี่ยรายช่วงเวลา (สำหรับกราฟ)
│   │   ├── render.py            # วาดกรอบ/ป้ายบนภาพวิดีโอ
│   │   ├── hvac.py              # ประมาณการประหยัดพลังงานแอร์
│   │   ├── zones.py             # โหลดค่าโซน/โต๊ะจาก config
│   │   └── static/view.html     # หน้าดูภาพกล้องแบบเดี่ยว (/view, กล้องโซนแรก)
│   ├── config/
│   │   ├── zones/zone_a.json    # โซน A: กล้อง, ชื่อร้าน/โซน, กรอบโต๊ะ, ตำแหน่งบนแผนผัง
│   │   ├── zones/zone_b.json    # โซน B
│   │   └── queue_zones.json     # วิดีโอคิว + โซนคิวของแต่ละคลิป
│   ├── data/
│   │   ├── videos/zone/         # zoneA/zoneB.MOV (ต้นฉบับ) + zoneA/zoneB_720p.mp4 (ที่ระบบใช้)
│   │   ├── videos/queue/        # queue.MOV (ต้นฉบับ) + queue_720p.mp4 (ที่ระบบใช้), seqNN.mp4 (dataset)
│   │   └── calibration/         # zone_a_ref.jpg, zone_b_ref.jpg, queue_ref.jpg = ภาพอ้างอิงที่ใช้วาดกรอบ
│   ├── models/                  # yolov8s.pt (ดาวน์โหลดอัตโนมัติ ไม่เก็บใน git)
│   └── tools/
│       ├── calibrate_rois.py    # ดู/วาดกรอบโต๊ะใหม่บนภาพอ้างอิงของโซน
│       ├── prepare_videos.py    # แปลงคลิปมือถือ (HEVC 1080p 60fps) เป็น 720p 30fps H.264
│       ├── build_queue_zones.py # สร้างโซนคิวของคลิป dataset จาก annotations
│       └── generate_demo_video.py
│
└── frontend/
    ├── package.json
    ├── vite.config.js           # dev proxy → backend
    ├── .env.example
    └── src/
        ├── App.jsx              # จัดวางหน้า dashboard
        ├── styles.css           # design tokens + สไตล์ทั้งหมด
        ├── components/          # ZoneSection, SeatMap, DensityChart, CameraPanel, QueuePanel, StatCard, LiveBadge
        └── lib/                 # useLiveStatus (WebSocket + polling), api, format
```

---

## ความต้องการของระบบ (Requirements)

| รายการ | เวอร์ชัน / หมายเหตุ |
|---|---|
| **Python** | 3.10 – 3.12 (ทดสอบกับ 3.12) |
| **Node.js** | 20.19+ หรือ 22.12+ (Vite 8 ต้องการ) พร้อม npm |
| พื้นที่ดิสก์ | ประมาณ 1.5 GB สำหรับ Python env (PyTorch) |
| อินเทอร์เน็ต | ตอนติดตั้ง และตอนรันครั้งแรกถ้ายังไม่มี `models/yolov8s.pt` |
| GPU (ไม่บังคับ) | NVIDIA (CUDA) หรือ Apple Silicon (`mps`) จะเร็วกว่า CPU มาก |

**Python packages** (`backend/requirements.txt`)

| แพ็กเกจ | ใช้ทำอะไร |
|---|---|
| `fastapi` | REST API + WebSocket |
| `uvicorn[standard]` | ASGI server |
| `python-dotenv` | อ่านไฟล์ `backend/.env` |
| `ultralytics` | YOLOv8 (ติดตั้ง `torch`, `torchvision` ให้อัตโนมัติ) |
| `opencv-python` | อ่านวิดีโอ, วาดกรอบ, เข้ารหัส JPEG, หน้าต่าง calibrate |
| `numpy` | จัดการภาพ |

เวอร์ชันที่ทดสอบแล้ว (macOS Apple Silicon, Python 3.12): fastapi 0.142 · uvicorn 0.54 · ultralytics 8.4 · torch 2.14 · opencv-python 4.14 · numpy 2.5

---

## การติดตั้ง

### 1) Python environment สำหรับ backend

**ตัวเลือก A — venv (แนะนำ)**

macOS / Linux

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Windows (PowerShell)

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**ตัวเลือก B — conda**

```bash
conda create -n smart-retail python=3.12 -y
conda activate smart-retail
pip install -r backend/requirements.txt
```

**ใช้การ์ดจอ NVIDIA** — ติดตั้ง PyTorch รุ่น CUDA ก่อน แล้วค่อยติดตั้ง requirements
(เลือกคำสั่งที่ตรงกับเวอร์ชัน CUDA ได้ที่ <https://pytorch.org/get-started/locally/>)
ส่วน Apple Silicon ไม่ต้องทำอะไรเพิ่ม ระบบจะใช้ `mps` ให้อัตโนมัติ

ตรวจสอบการติดตั้ง:

```bash
python -c "import torch, ultralytics, cv2; print(torch.__version__, ultralytics.__version__, cv2.__version__)"
```

### 2) ไฟล์ตั้งค่า (ไม่บังคับ)

ค่าเริ่มต้นใช้ได้ทันที ถ้าต้องการเปลี่ยนกล้อง/โมเดล/พอร์ต:

```bash
cp backend/.env.example backend/.env
```

### 3) วิดีโอ

ระบบเล่นไฟล์ `*_720p.mp4` ไม่ใช่ `.MOV` ต้นฉบับจากมือถือ
เพราะ HEVC 1080p 60fps สามไฟล์พร้อมกันถอดรหัสหนักจน CPU เต็มก่อน YOLO จะได้ทำงาน
ถ้ายังไม่มีไฟล์ `_720p.mp4` หรือเปลี่ยนคลิปต้นฉบับ ให้สร้างใหม่ (ต้องมี ffmpeg ที่ถอด HEVC และมี libx264):

```bash
cd backend
python tools/prepare_videos.py --force
```

### 4) โมเดล YOLO

ไฟล์ `backend/models/yolov8s.pt` (~22 MB) ไม่ได้เก็บใน git
ถ้ายังไม่มี ระบบจะดาวน์โหลดให้อัตโนมัติตอนรันครั้งแรก (หรือนำไฟล์มาวางในโฟลเดอร์นี้เอง)

### 5) Frontend

จากโฟลเดอร์ราก (ติดตั้ง `concurrently` ที่ราก + dependencies ของ frontend):

```bash
npm run setup
```

---

## การรัน

### คำสั่งเดียว (macOS / Linux / Windows)

```bash
npm run dev
```

- Backend → <http://localhost:8000> (Swagger docs: <http://localhost:8000/docs>)
- Dashboard → **<http://localhost:5173>**

สคริปต์จะใช้ Python จาก `backend/.venv` ให้อัตโนมัติ ถ้าใช้ conda ให้ `conda activate smart-retail` ก่อนรัน

### แยก 2 terminal

```bash
cd backend
source .venv/bin/activate
python run.py
```

```bash
cd frontend
npm run dev
```

### Windows

ดับเบิลคลิก `scripts/start_all.bat` (เปิด backend และ frontend คนละหน้าต่าง)

### Build สำหรับ production

```bash
npm run build
```

ไฟล์อยู่ที่ `frontend/dist/` — ถ้าโฮสต์คนละ origin กับ backend ให้ตั้ง `VITE_API_BASE_URL` (ดู `frontend/.env.example`) ก่อน build

---

## การตั้งค่า (backend/.env)

| ตัวแปร | ค่าเริ่มต้น | คำอธิบาย |
|---|---|---|
| `BACKEND_HOST` / `BACKEND_PORT` | `0.0.0.0` / `8000` | ที่อยู่ของ backend |
| `ZONE_CONFIGS` | `config/zones/zone_a.json,config/zones/zone_b.json` | ไฟล์ของแต่ละโซน คั่นด้วย `,` (หนึ่งไฟล์ = หนึ่งกล้อง) |
| `QUEUE_CONFIG` | `config/queue_zones.json` | วิดีโอคิวและโซนคิว |
| `QUEUE_SERVICE_SEC` | `30` | เวลาบริการเฉลี่ยต่อคน (เวลารอ = จำนวนคน × ค่านี้) |
| `YOLO_MODEL` | `models/yolov8s.pt` | ไฟล์โมเดล (`yolov8n.pt` เร็วกว่าแต่แม่นน้อยกว่า) |
| `YOLO_DEVICE` | `auto` | `auto` (CUDA → mps → cpu), `cpu`, `mps`, `0` |
| `YOLO_IMGSZ` | `480` | ขนาดภาพที่ส่งเข้าโมเดล |
| `YOLO_CONF` | `0.18` | ค่าความมั่นใจขั้นต่ำ (ต่ำไว้สำหรับที่แสงน้อย) |
| `INFERENCE_INTERVAL_SEC` | `0.25` | ตรวจจับคนทุกกี่วินาที ต่อกล้อง (ทุกกล้องใช้โมเดลเดียวกันทีละเฟรม เครื่องช้าจะห่างขึ้นเอง) |
| `ALIGN_INTERVAL_SEC` | `1.0` | ขยับกรอบตามกล้องทุกกี่วินาที (เฉพาะโซน/คลิปที่มี `reference_image`) |
| `STREAM_MAX_FPS` | `30` | เฟรมเรตสูงสุดของภาพที่ส่งไปหน้าเว็บ (คลิป 60fps จะส่งทุก 2 เฟรม) |
| `DWELL_SEC` | `2.5` | ต้องอยู่ในกรอบต่อเนื่องกี่วินาทีจึงนับว่า "มีผู้ใช้งาน" |
| `CLEAR_SEC` | `2.0` | ต้องว่างต่อเนื่องกี่วินาทีจึงกลับเป็น "ว่าง" |
| `HISTORY_BUCKET_SEC` | `60` | ความยาวแต่ละแท่งของกราฟ (วินาที) — ใช้ `3600` เพื่อดูรายชั่วโมง |
| `HISTORY_BUCKETS` | `12` | จำนวนแท่งในกราฟ |

ถ้าเปลี่ยนพอร์ต backend ให้ตั้ง `BACKEND_URL` ใน `frontend/.env.local` ด้วย (ดู `frontend/.env.example`)

---

## ปรับกรอบโต๊ะ / เพิ่มโต๊ะ

หนึ่งโซน = หนึ่งกล้อง = หนึ่งไฟล์ใน `backend/config/zones/` (เพิ่มโซนได้โดยเพิ่มไฟล์แล้วใส่ใน `ZONE_CONFIGS`):

```jsonc
{
  "id": "A",                        // ใช้ใน /video_feed?zone=A และ /api/history?zone=A (ห้ามซ้ำ)
  "site": "Gourmet Eats",           // ชื่อร้าน (แสดงบนหัวแดชบอร์ด)
  "zone": "โซน A",
  "source": "data/videos/zone/zoneA_720p.mp4",          // ไฟล์วิดีโอ, rtsp://... หรือเลขเว็บแคม
  "reference_image": "data/calibration/zone_a_ref.jpg", // ไม่บังคับ: ภาพที่ใช้วาดกรอบ มีแล้วกรอบจะขยับตามกล้อง
  "frame_size": [1920, 1080],       // ขนาดภาพที่ใช้วาดกรอบ (ระบบจะ scale ให้อัตโนมัติ)
  "map_grid": [5, 3],               // ตารางของแผนผังที่นั่ง [คอลัมน์, แถว]
  "tables": [
    {
      "id": "A10",
      "name": "A10",                // ชื่อบนภาพวิดีโอ (ภาษาอังกฤษ — OpenCV วาดภาษาไทยไม่ได้)
      "label": "A10",               // ชื่อบนหน้าเว็บ (ตั้งตามโซน: A01, A02, … / B01, B02, …)
      "seats": 6,                   // จำนวนที่นั่ง ใช้คำนวณที่นั่งว่าง
      "roi": [400, 620, 800, 980],  // [x1, y1, x2, y2] บนภาพขนาด frame_size: ตัวโต๊ะ + ม้านั่งรอบโต๊ะ
      "map": [1, 3, 2, 1]           // ตำแหน่งบนแผนผัง [คอลัมน์, แถว, กว้าง, สูง]
    }
  ]
}
```

ใช้เครื่องมือช่วยวาดกรอบ (รันใน `backend/` โดยเปิด venv แล้ว) ซึ่งวาดบน `reference_image` ของโซนนั้น:

```bash
python tools/calibrate_rois.py --zone config/zones/zone_a.json        # สร้าง data/calibration/calibration_preview.jpg ไว้ตรวจกรอบ
python tools/calibrate_rois.py --zone config/zones/zone_a.json --gui  # วาดใหม่ด้วยเมาส์: กด 1-9 เลือกโต๊ะ, ลากเมาส์, s = บันทึก, q = ออก
```

กรอบโต๊ะชุดปัจจุบันกำหนดทีละโต๊ะบนภาพอ้างอิง (โซน A 11 โต๊ะ 54 ที่นั่ง, โซน B 11 โต๊ะ 60 ที่นั่ง)
ใช้ YOLO class `dining table` / `bench` ช่วยชี้ตำแหน่ง แล้วตรวจกับตำแหน่งคนที่ตรวจพบตลอดทั้งคลิป
กรอบซ้อนกันได้ (มุมกล้องเฉียง) เพราะคนหนึ่งคนจะถูกนับให้โต๊ะเดียวเสมอ

---

## หน้าเว็บแสดงอะไรบ้าง

| ส่วน | แสดง | ข้อมูลจาก backend |
|---|---|---|
| ภาพรวม (บนสุด) | ชื่อร้าน + `LIVE hh:mm`, โต๊ะว่างของแต่ละโซน, จำนวนคนในคิว, ปุ่มไปยังแต่ละส่วน | `site`, `updated_at`, `zones[].summary`, `queue.length` |
| แท็บโซน (A, B) | กดสลับโซนได้แบบเดียวกับแท็บคิว (จำโซนที่เลือกไว้ในเบราว์เซอร์) การ์ดด้านล่างนี้แสดงของโซนที่เลือก | `zones[]` |
| โต๊ะว่างทั้งโต๊ะ | `ว่าง / ทั้งหมด` | `summary.empty_tables`, `summary.total_tables` |
| ที่นั่งว่าง | `ว่าง / ทั้งหมด` ของทั้งโซน | `summary.free_seats`, `summary.total_seats` |
| ความหนาแน่นเฉลี่ย | % โต๊ะที่มีผู้ใช้งานตอนนี้ | `summary.occupancy_pct` |
| แผนผังที่นั่ง | ช่องละ 1 โต๊ะ (A01, A02, …) พร้อม `ว่าง/ทั้งหมด` และจุดแทนที่นั่ง (จุดกลวง = ว่าง): **แดง = ว่างทั้งโต๊ะ**, ชมพู = มีที่ว่างบางส่วน, เทา = เต็ม | `tables[].free_seats`, `seats_taken`, `seats` |
| ความหนาแน่นตามช่วงเวลา | ค่าเฉลี่ยต่อช่วงเวลา: แดง ≥75%, ดำ 50–74%, เทา <50% (ชี้เมาส์ดูค่า) | `history` |
| ภาพจากกล้อง | วิดีโอสดพร้อมกรอบโต๊ะ (เขียว = ว่าง, เหลือง = กำลังยืนยัน, ส้ม = กำลังจะว่าง, แดง = มีผู้ใช้งาน), สถานะรายโต๊ะ, จำนวนคน, สถานะการขยับกรอบตามกล้อง | `/video_feed?zone=…`, `tables[]`, `stream` |

หน้าเว็บรับข้อมูลผ่าน WebSocket และสลับไปดึง `/api/status` ทุก 2 วินาทีอัตโนมัติถ้า WebSocket หลุด
ถ้า backend ดับ ป้ายจะเป็น `OFFLINE` และจะต่อใหม่เองเมื่อ backend กลับมา

### การ์ด "คิวหน้าร้าน — วิเคราะห์จากวิดีโอ"

อยู่ล่างสุดของหน้า ค่าเริ่มต้นคือแท็บ **กล้องหน้าร้าน** (`queue_720p.mp4` คนต่อแถวหน้าเคาน์เตอร์ โซนคิวขยับตามกล้อง)
และยังมีคลิปตัวอย่างจาก Collective Activity Dataset อีก 7 คลิป (seq10, 25, 26, 27, 39, 40, 41) ใน `backend/data/videos/queue/`
กดแท็บเพื่อสลับคลิป — แสดงจำนวนคนในโซนคิว, เวลารอโดยประมาณ (จำนวนคน × `QUEUE_SERVICE_SEC`),
ระดับคิว (สั้น ≤3 / ปานกลาง ≤7 / ยาว) และแนวโน้ม 1 นาทีล่าสุด

- นับคนด้วย YOLOv8 เดียวกับระบบโต๊ะ โดยนับเฉพาะคนที่จุดกึ่งกลางกรอบอยู่ในโซนคิวของคลิปนั้น แล้วเฉลี่ยแบบ median 5 ตัวอย่างล่าสุดกันภาพกะพริบ
- โซนคิวของแต่ละคลิปอยู่ใน `backend/config/queue_zones.json` สร้างจากกล่อง label "queueing" ใน `annotations.txt` ของ dataset:
  `python tools/build_queue_zones.py --annotations <โฟลเดอร์ ActivityDataset>`
- API: `GET /api/queue`, `POST /api/queue/source` (`{"id": "seq27"}`), `GET /queue_feed` (MJPEG) — ข้อมูลคิวอยู่ใน `/api/status` และ `/ws` ที่ key `queue` ด้วย

---

## API

| Method | Path | คำอธิบาย |
|---|---|---|
| GET | `/api/status` | ข้อมูลทั้งหมดสำหรับแดชบอร์ด (ทุกโซน + คิว) |
| GET | `/api/tables` | `{"A": {"A01": "Empty", "A10": "Occupied", ...}, "B": {...}}` |
| GET | `/api/history` | ความหนาแน่นรายช่วงเวลาของทุกโซน (`?zone=A` เอาโซนเดียว) |
| WS | `/ws` | ส่ง payload แบบเดียวกับ `/api/status` ทุก 0.5 วินาที |
| GET | `/video_feed?zone=A` | MJPEG stream ของโซนนั้น (ไม่ใส่ `zone` = โซนแรก, โซนที่ไม่มีได้ 404) |
| GET | `/api/queue` | สถานะคิวจากวิดีโอที่เลือกอยู่ |
| POST | `/api/queue/source` | สลับวิดีโอคิว `{"id": "queue"}` หรือ `{"id": "seq27"}` |
| GET | `/queue_feed` | MJPEG ของวิดีโอคิวพร้อมโซนคิวและกรอบคน |
| GET | `/view` | หน้าดูภาพกล้องอย่างเดียว |
| GET | `/docs` | Swagger UI |

ตัวอย่าง `GET /api/status` (แสดงโซนเดียว และตัด `tables`, `history`, `queue` ให้สั้นลง):

```json
{
  "site": { "name": "Gourmet Eats" },
  "zones": [
    {
      "site": { "id": "A", "name": "Gourmet Eats", "zone": "โซน A", "map_grid": [5, 3] },
      "summary": {
        "total_tables": 11, "occupied_tables": 2, "empty_tables": 9, "occupancy_pct": 18.2,
        "total_seats": 54, "free_seats": 51, "persons_detected": 3
      },
      "tables": [
        {
          "id": "A10", "name": "A10", "label": "A10", "seats": 6, "map": [1, 3, 2, 1],
          "status": "Occupied", "state": "OCCUPIED", "dwell_sec": 6.1, "clearance_sec": 0.0,
          "people": 2, "seats_taken": 2, "free_seats": 4
        }
      ],
      "history": { "bucket_sec": 60, "points": [{ "start": 1791195120, "occupancy_pct": 38.2 }] },
      "stream": {
        "source": "zoneA_720p.mp4", "resolution": "1280x720", "native_fps": 30.0, "fps": 30.0,
        "model": "yolov8s.pt", "device": "cpu", "detector_ready": true, "roi_tracking": "on", "error": null
      },
      "thresholds": { "dwell_sec": 2.5, "clear_sec": 2.0 },
      "hvac": { "power_reduction_pct": 15, "...": "..." },
      "updated_at": 1791195600.12
    }
  ],
  "queue": { "active": "queue", "length": 3, "wait_sec": 90, "level": "short", "...": "..." },
  "updated_at": 1791195600.12
}
```

- `stream.roi_tracking` — `on` (กรอบขยับตามกล้อง), `holding` (จับคู่ภาพไม่ได้ ใช้ตำแหน่งล่าสุด), `off` (ไม่มี `reference_image` กรอบคงที่)

- `status` — `Empty` / `Occupied` (ค่าทางการหลัง debounce)
- `state` — `EMPTY` → `CONFIRMING` → `OCCUPIED` → `CLEARING` → `EMPTY`
- `history.points[].occupancy_pct` เป็น `null` ถ้าช่วงนั้นยังไม่มีข้อมูล

---

## หลักการทำงาน

1. **ตรวจจับคน** — YOLOv8s เฉพาะ class 0 (`person`), confidence 0.18, imgsz 480 ทุก 0.25 วินาทีต่อกล้อง
   ทุกกล้องใช้โมเดลตัวเดียวกันทีละเฟรม (โหลดครั้งเดียว ไม่แย่ง CPU กันเอง)
   เฟรมระหว่างนั้นใช้ผลล่าสุด ทำให้วิดีโอเล่นลื่นแม้โมเดลช้ากว่าเฟรมเรต
   บน CPU 16 thread ได้ ~3.7 ครั้ง/วินาที/กล้อง ใช้ CPU ราว 3.5 core สำหรับ 3 กล้อง
2. **คนอยู่ที่โต๊ะไหน** — ใช้ "จุดสะโพก" ของคน (กึ่งกลางแนวนอน, 60% จากหัวลงมา) ถ้าอยู่ในกรอบโต๊ะไหนก็นับให้โต๊ะนั้น
   ถ้าอยู่ในหลายกรอบ (โต๊ะซ้อนกันในมุมเฉียง) จะนับให้กรอบที่เล็กที่สุดโต๊ะเดียว และตัดกรอบคนที่ซ้อนอยู่ในกรอบใหญ่กว่า ≥70% (ตรวจจับซ้ำคนเดิม) ทิ้งก่อน
   **ที่นั่งว่าง** = ที่นั่ง − จำนวนคนที่โต๊ะ (median 5 ครั้งล่าสุด) นับเฉพาะโต๊ะที่ยืนยันแล้วว่ามีผู้ใช้งาน
3. **กรอบขยับตามกล้อง** — คลิปโซน A/B และคิวถ่ายด้วยมือถือ ภาพเลื่อนได้ถึง ~200 px และซูมเข้าออก
   ทุก 1 วินาทีระบบจับคู่จุดเด่น (ORB) ระหว่างเฟรมปัจจุบันกับ `reference_image` หา shift/หมุน/scale ด้วย RANSAC
   แล้วย้ายกรอบโต๊ะตาม ถ้าจับคู่ไม่ได้จะใช้ตำแหน่งล่าสุด
4. **Debounce กันกะพริบ** — ต้องอยู่ต่อเนื่อง 2.5 วินาทีจึงเป็น "มีผู้ใช้งาน" (คนเดินผ่านไม่นับ)
   และต้องว่างต่อเนื่อง 2.0 วินาทีจึงกลับเป็น "ว่าง"
5. **ความหนาแน่นตามช่วงเวลา** — เก็บ % โต๊ะที่มีผู้ใช้งานทุกครั้งที่ตรวจจับ แล้วเฉลี่ยตามช่วงเวลา
   เก็บในหน่วยความจำ (**รีสตาร์ต backend แล้วกราฟเริ่มใหม่**)
6. **วิดีโอ** — ไฟล์วิดีโอเล่นวนตามเฟรมเรตจริงโดยไม่ seek (การ seek ไฟล์ HEVC/.MOV ใช้เวลาหลายวินาที)
   คลิปที่เกิน `STREAM_MAX_FPS` จะข้ามเฟรม ถ้าเครื่องถอดรหัสไม่ทันจะเล่นช้าลงแทนการกระตุก
   ส่วนสตรีม RTSP จะต่อใหม่อัตโนมัติเมื่อหลุด
7. **HVAC** — API ยังคำนวณการลดกำลังแอร์ตามจำนวนโต๊ะที่ใช้งาน (`hvac`) และแสดงบนแถบด้านบนของวิดีโอ

---

## แก้ปัญหาเบื้องต้น

| อาการ | วิธีแก้ |
|---|---|
| `Address already in use` (พอร์ต 8000) | มี backend ตัวเก่ารันอยู่ — ปิดก่อน (`lsof -i :8000` ดู PID) หรือเปลี่ยน `BACKEND_PORT` แล้วตั้ง `BACKEND_URL` ของ frontend ให้ตรงกัน |
| หน้าเว็บขึ้น `OFFLINE` | backend ยังไม่รัน หรือ `BACKEND_URL` ไม่ตรงพอร์ต |
| `ModuleNotFoundError: fastapi` | ยังไม่ได้ activate venv / conda env |
| FPS ต่ำ | ใช้ GPU (`YOLO_DEVICE`), เพิ่ม `INFERENCE_INTERVAL_SEC`, ลด `YOLO_IMGSZ` หรือใช้ `yolov8n.pt` — การถอดรหัสวิดีโอ 1080×1920 HEVC ใช้ CPU สูง |
| `CCTV source not found` | ตรวจ `"source"` ในไฟล์โซน (`backend/config/zones/*.json`, path อิงจากโฟลเดอร์ `backend/`) ถ้าไม่มีไฟล์ `*_720p.mp4` ให้รัน `python tools/prepare_videos.py` |
| CPU เต็ม / ภาพกระตุกเมื่อใช้ `.MOV` จากมือถือตรงๆ | ใช้ไฟล์ `_720p.mp4` จาก `tools/prepare_videos.py` แทน (HEVC 1080p 60fps ถอดรหัสหนักกว่า ~10 เท่า) |
| กรอบโต๊ะเลื่อนผิดที่ | ดูสถานะ "กรอบโต๊ะขยับตามกล้อง" บนหน้าเว็บ ถ้าเป็น "ใช้ตำแหน่งล่าสุด" นานๆ แปลว่าภาพต่างจาก `reference_image` มาก ให้ถ่ายภาพอ้างอิงใหม่แล้ววาดกรอบใหม่ |
| ดาวน์โหลดโมเดลไม่ได้ (ออฟไลน์) | วาง `yolov8s.pt` ไว้ใน `backend/models/` เอง — ถ้าโหลด YOLO ไม่ได้ ระบบจะใช้ OpenCV HOG แทน (แม่นน้อยกว่า) |
| หน้าต่าง `--gui` ของ calibrate ไม่ขึ้น | ต้องใช้ `opencv-python` (ไม่ใช่ `-headless`) และรันบนเครื่องที่มีหน้าจอ |
