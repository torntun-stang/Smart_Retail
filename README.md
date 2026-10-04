# SmartSeat AI — Smart Retail Zone Occupancy

ระบบตรวจจับการใช้งานโต๊ะจากกล้อง CCTV ด้วย **YOLOv8** แล้วแสดงผลแบบเรียลไทม์บนแดชบอร์ด:
จำนวนโต๊ะว่าง, ความหนาแน่น, แผนผังที่นั่ง, กราฟความหนาแน่นตามช่วงเวลา และภาพจากกล้องที่วาดกรอบโต๊ะ (ว่าง / ไม่ว่าง)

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
 CCTV source (ไฟล์วิดีโอ / RTSP / เว็บแคม)
        │
        ▼
 backend/  ─ FastAPI + OpenCV + YOLOv8 ─────────────────────────────────────────
   capture thread    อ่านเฟรม → วาดกรอบโต๊ะ/คน → เข้ารหัส JPEG ──►  GET /video_feed (MJPEG)
   inference thread  ตรวจจับคน → เทียบกับกรอบโต๊ะ (ROI) → debounce → เก็บประวัติความหนาแน่น
        │
        │  GET /api/status  ·  WebSocket /ws (ส่งข้อมูลทุก 0.5 วินาที)
        ▼
 frontend/ ─ React + Vite  (http://localhost:5173) ─────────────────────────────
   การ์ดสรุป · แผนผังที่นั่ง · กราฟความหนาแน่นตามช่วงเวลา · ภาพจากกล้อง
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
│   │   ├── pipeline.py          # thread อ่านวิดีโอ + thread ตรวจจับ
│   │   ├── detector.py          # YOLOv8 (fallback: OpenCV HOG)
│   │   ├── occupancy.py         # เช็กคนในกรอบโต๊ะ + debounce
│   │   ├── history.py           # ความหนาแน่นเฉลี่ยรายช่วงเวลา (สำหรับกราฟ)
│   │   ├── render.py            # วาดกรอบ/ป้ายบนภาพวิดีโอ
│   │   ├── hvac.py              # ประมาณการประหยัดพลังงานแอร์
│   │   ├── zones.py             # โหลดค่าโต๊ะจาก config
│   │   └── static/view.html     # หน้าดูภาพกล้องแบบเดี่ยว (/view)
│   ├── config/
│   │   └── table_rois.json      # ชื่อร้าน/โซน, กรอบโต๊ะ, ตำแหน่งบนแผนผัง
│   ├── data/
│   │   ├── videos/              # Mock_cctv1.MOV (วิดีโอทดสอบหลัก), sample_cctv.mp4
│   │   └── calibration/         # ภาพอ้างอิงจากเครื่องมือ calibrate
│   ├── models/                  # yolov8s.pt (ดาวน์โหลดอัตโนมัติ ไม่เก็บใน git)
│   └── tools/
│       ├── calibrate_rois.py    # ดู/วาดกรอบโต๊ะใหม่บนภาพจากกล้อง
│       └── generate_demo_video.py
│
└── frontend/
    ├── package.json
    ├── vite.config.js           # dev proxy → backend
    ├── .env.example
    └── src/
        ├── App.jsx              # จัดวางหน้า dashboard
        ├── styles.css           # design tokens + สไตล์ทั้งหมด
        ├── components/          # LiveBadge, StatCard, SeatMap, DensityChart, CameraPanel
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

### 3) โมเดล YOLO

ไฟล์ `backend/models/yolov8s.pt` (~22 MB) ไม่ได้เก็บใน git
ถ้ายังไม่มี ระบบจะดาวน์โหลดให้อัตโนมัติตอนรันครั้งแรก (หรือนำไฟล์มาวางในโฟลเดอร์นี้เอง)

### 4) Frontend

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
| `CCTV_SOURCE` | `data/videos/Mock_cctv1.MOV` | ไฟล์วิดีโอ, URL สตรีม (`rtsp://user:pass@ip:554/...`) หรือเลขเว็บแคม (`0`) |
| `TABLE_CONFIG` | `config/table_rois.json` | ไฟล์กำหนดโต๊ะของกล้องนี้ |
| `YOLO_MODEL` | `models/yolov8s.pt` | ไฟล์โมเดล (`yolov8n.pt` เร็วกว่าแต่แม่นน้อยกว่า) |
| `YOLO_DEVICE` | `auto` | `auto` (CUDA → mps → cpu), `cpu`, `mps`, `0` |
| `YOLO_IMGSZ` | `480` | ขนาดภาพที่ส่งเข้าโมเดล |
| `YOLO_CONF` | `0.18` | ค่าความมั่นใจขั้นต่ำ (ต่ำไว้สำหรับที่แสงน้อย) |
| `INFERENCE_INTERVAL_SEC` | `0.25` | ตรวจจับคนทุกกี่วินาที |
| `DWELL_SEC` | `2.5` | ต้องอยู่ในกรอบต่อเนื่องกี่วินาทีจึงนับว่า "มีผู้ใช้งาน" |
| `CLEAR_SEC` | `2.0` | ต้องว่างต่อเนื่องกี่วินาทีจึงกลับเป็น "ว่าง" |
| `HISTORY_BUCKET_SEC` | `60` | ความยาวแต่ละแท่งของกราฟ (วินาที) — ใช้ `3600` เพื่อดูรายชั่วโมง |
| `HISTORY_BUCKETS` | `12` | จำนวนแท่งในกราฟ |

ถ้าเปลี่ยนพอร์ต backend ให้ตั้ง `BACKEND_URL` ใน `frontend/.env.local` ด้วย (ดู `frontend/.env.example`)

---

## ปรับกรอบโต๊ะ / เพิ่มโต๊ะ

ทุกอย่างของกล้องหนึ่งตัวอยู่ใน `backend/config/table_rois.json`:

```jsonc
{
  "site": "Gourmet Eats",          // ชื่อร้าน (แสดงบนหัวแดชบอร์ด)
  "zone": "โซน A",
  "frame_size": [1080, 1920],      // ขนาดภาพที่ใช้วาดกรอบ (ระบบจะ scale ให้อัตโนมัติ)
  "map_grid": [2, 2],              // ตารางของแผนผังที่นั่ง [คอลัมน์, แถว]
  "tables": [
    {
      "id": "Middle_Table",
      "name": "Middle Table",      // ชื่อบนภาพวิดีโอ (ภาษาอังกฤษ — OpenCV วาดภาษาไทยไม่ได้)
      "label": "โต๊ะกลาง",          // ชื่อบนหน้าเว็บ
      "seats": 4,
      "roi": [140, 740, 780, 1200], // [x1, y1, x2, y2] บนภาพขนาด frame_size
      "map": [1, 1, 1, 1]           // ตำแหน่งบนแผนผัง [คอลัมน์, แถว, กว้าง, สูง]
    }
  ]
}
```

ใช้เครื่องมือช่วยวาดกรอบ (รันใน `backend/` โดยเปิด venv แล้ว):

```bash
python tools/calibrate_rois.py          # สร้าง data/calibration/calibration_preview.jpg ไว้ตรวจกรอบ
python tools/calibrate_rois.py --gui    # วาดใหม่ด้วยเมาส์: กด 1-9 เลือกโต๊ะ, ลากเมาส์, s = บันทึก, q = ออก
```

---

## หน้าเว็บแสดงอะไรบ้าง

| ส่วน | แสดง | ข้อมูลจาก backend |
|---|---|---|
| หัวการ์ด | ชื่อร้าน + `LIVE hh:mm` (เวลาที่ประมวลผลล่าสุด) | `site`, `updated_at` |
| โต๊ะว่าง | `ว่าง / ทั้งหมด` | `summary.empty_tables`, `summary.total_tables` |
| ความหนาแน่นเฉลี่ย | % โต๊ะที่มีผู้ใช้งานตอนนี้ | `summary.occupancy_pct` |
| แผนผังที่นั่ง | ช่องละ 1 โต๊ะ: **แดง = ว่าง**, เทา = มีผู้ใช้งาน (+ สถานะกำลังยืนยัน/กำลังจะว่าง) | `tables[]` |
| ความหนาแน่นตามช่วงเวลา | ค่าเฉลี่ยต่อช่วงเวลา: แดง ≥75%, ดำ 50–74%, เทา <50% (ชี้เมาส์ดูค่า) | `history` |
| ภาพจากกล้อง | วิดีโอสดพร้อมกรอบโต๊ะ (เขียว = ว่าง, เหลือง = กำลังยืนยัน, ส้ม = กำลังจะว่าง, แดง = มีผู้ใช้งาน), สถานะรายโต๊ะ, จำนวนคน | `/video_feed`, `tables[]`, `stream` |

หน้าเว็บรับข้อมูลผ่าน WebSocket และสลับไปดึง `/api/status` ทุก 2 วินาทีอัตโนมัติถ้า WebSocket หลุด
ถ้า backend ดับ ป้ายจะเป็น `OFFLINE` และจะต่อใหม่เองเมื่อ backend กลับมา

### การ์ด "คิวหน้าร้าน — วิเคราะห์จากวิดีโอ"

อยู่ล่างสุดของหน้า เล่นวิดีโอคิว 7 คลิปใน `backend/data/videos/queue/` (seq10, 25, 26, 27, 39, 40, 41 จาก Collective Activity Dataset)
กดแท็บ `seqNN` เพื่อสลับคลิป — แสดงจำนวนคนในโซนคิว, เวลารอโดยประมาณ (จำนวนคน × `QUEUE_SERVICE_SEC`),
ระดับคิว (สั้น ≤3 / ปานกลาง ≤7 / ยาว) และแนวโน้ม 1 นาทีล่าสุด

- นับคนด้วย YOLOv8 เดียวกับระบบโต๊ะ โดยนับเฉพาะคนที่จุดกึ่งกลางกรอบอยู่ในโซนคิวของคลิปนั้น แล้วเฉลี่ยแบบ median 5 ตัวอย่างล่าสุดกันภาพกะพริบ
- โซนคิวของแต่ละคลิปอยู่ใน `backend/config/queue_zones.json` สร้างจากกล่อง label "queueing" ใน `annotations.txt` ของ dataset:
  `python tools/build_queue_zones.py --annotations <โฟลเดอร์ ActivityDataset>`
- API: `GET /api/queue`, `POST /api/queue/source` (`{"id": "seq27"}`), `GET /queue_feed` (MJPEG) — ข้อมูลคิวอยู่ใน `/api/status` และ `/ws` ที่ key `queue` ด้วย

---

## API

| Method | Path | คำอธิบาย |
|---|---|---|
| GET | `/api/status` | ข้อมูลทั้งหมดสำหรับแดชบอร์ด |
| GET | `/api/tables` | `{"Middle_Table": "Occupied", ...}` |
| GET | `/api/history` | ความหนาแน่นรายช่วงเวลา |
| WS | `/ws` | ส่ง payload แบบเดียวกับ `/api/status` ทุก 0.5 วินาที |
| GET | `/video_feed` | MJPEG stream (ใช้ใน `<img src>` ได้เลย) |
| GET | `/api/queue` | สถานะคิวจากวิดีโอที่เลือกอยู่ |
| POST | `/api/queue/source` | สลับวิดีโอคิว `{"id": "seq27"}` |
| GET | `/queue_feed` | MJPEG ของวิดีโอคิวพร้อมโซนคิวและกรอบคน |
| GET | `/view` | หน้าดูภาพกล้องอย่างเดียว |
| GET | `/docs` | Swagger UI |

ตัวอย่าง `GET /api/status` (ตัด `tables` และ `history` ให้สั้นลง):

```json
{
  "site": { "name": "Gourmet Eats", "zone": "โซน A", "map_grid": [2, 2] },
  "summary": {
    "total_tables": 3, "occupied_tables": 1, "empty_tables": 2,
    "occupancy_pct": 33.3, "persons_detected": 1
  },
  "tables": [
    {
      "id": "Middle_Table", "name": "Middle Table", "label": "โต๊ะกลาง", "seats": 4,
      "map": [1, 1, 1, 1],
      "status": "Empty", "state": "EMPTY", "dwell_sec": 0.0, "clearance_sec": 3.34
    }
  ],
  "history": {
    "bucket_sec": 60,
    "points": [
      { "start": 1791124140, "occupancy_pct": 20.9 },
      { "start": 1791124200, "occupancy_pct": 36.7 }
    ]
  },
  "stream": {
    "source": "Mock_cctv1.MOV", "resolution": "1080x1920", "native_fps": 30.0, "fps": 18.2,
    "model": "yolov8s.pt", "device": "mps", "detector_ready": true, "error": null
  },
  "thresholds": { "dwell_sec": 2.5, "clear_sec": 2.0 },
  "hvac": {
    "power_reduction_pct": 25, "status_text": "Zone HVAC Power: Reduced by 25% (1/3 tables occupied)",
    "fan_mode": "Eco Moderate (55% Speed)", "estimated_power_kw": 5.4, "base_power_kw": 9.2,
    "co2_saved_kg": 9.5, "temperature_setpoint_c": 25.0
  },
  "updated_at": 1791124235.77
}
```

- `status` — `Empty` / `Occupied` (ค่าทางการหลัง debounce)
- `state` — `EMPTY` → `CONFIRMING` → `OCCUPIED` → `CLEARING` → `EMPTY`
- `history.points[].occupancy_pct` เป็น `null` ถ้าช่วงนั้นยังไม่มีข้อมูล

---

## หลักการทำงาน

1. **ตรวจจับคน** — YOLOv8s เฉพาะ class 0 (`person`), confidence 0.18, imgsz 480 ทุก 0.25 วินาที
   เฟรมระหว่างนั้นใช้ผลล่าสุด ทำให้วิดีโอเล่นลื่นแม้โมเดลช้ากว่าเฟรมเรต
2. **คนอยู่ที่โต๊ะไหน** — นับว่าอยู่ที่โต๊ะเมื่อจุดกึ่งกลางกรอบคนอยู่ใน ROI **หรือ** กรอบคนทับ ROI ≥ 20%
3. **Debounce กันกะพริบ** — ต้องอยู่ต่อเนื่อง 2.5 วินาทีจึงเป็น "มีผู้ใช้งาน" (คนเดินผ่านไม่นับ)
   และต้องว่างต่อเนื่อง 2.0 วินาทีจึงกลับเป็น "ว่าง"
4. **ความหนาแน่นตามช่วงเวลา** — เก็บ % โต๊ะที่มีผู้ใช้งานทุกครั้งที่ตรวจจับ แล้วเฉลี่ยตามช่วงเวลา
   เก็บในหน่วยความจำ (**รีสตาร์ต backend แล้วกราฟเริ่มใหม่**)
5. **วิดีโอ** — ไฟล์วิดีโอเล่นวนตามเฟรมเรตจริงโดยไม่ seek (การ seek ไฟล์ HEVC/.MOV ใช้เวลาหลายวินาที)
   ถ้าเครื่องถอดรหัสไม่ทันจะเล่นช้าลงแทนการกระตุก ส่วนสตรีม RTSP จะต่อใหม่อัตโนมัติเมื่อหลุด
6. **HVAC** — API ยังคำนวณการลดกำลังแอร์ตามจำนวนโต๊ะที่ใช้งาน (`hvac`) และแสดงบนแถบด้านบนของวิดีโอ

---

## แก้ปัญหาเบื้องต้น

| อาการ | วิธีแก้ |
|---|---|
| `Address already in use` (พอร์ต 8000) | มี backend ตัวเก่ารันอยู่ — ปิดก่อน (`lsof -i :8000` ดู PID) หรือเปลี่ยน `BACKEND_PORT` แล้วตั้ง `BACKEND_URL` ของ frontend ให้ตรงกัน |
| หน้าเว็บขึ้น `OFFLINE` | backend ยังไม่รัน หรือ `BACKEND_URL` ไม่ตรงพอร์ต |
| `ModuleNotFoundError: fastapi` | ยังไม่ได้ activate venv / conda env |
| FPS ต่ำ | ใช้ GPU (`YOLO_DEVICE`), เพิ่ม `INFERENCE_INTERVAL_SEC`, ลด `YOLO_IMGSZ` หรือใช้ `yolov8n.pt` — การถอดรหัสวิดีโอ 1080×1920 HEVC ใช้ CPU สูง |
| `CCTV source not found` | ตรวจ `CCTV_SOURCE` ใน `backend/.env` (path อิงจากโฟลเดอร์ `backend/`) |
| ดาวน์โหลดโมเดลไม่ได้ (ออฟไลน์) | วาง `yolov8s.pt` ไว้ใน `backend/models/` เอง — ถ้าโหลด YOLO ไม่ได้ ระบบจะใช้ OpenCV HOG แทน (แม่นน้อยกว่า) |
| หน้าต่าง `--gui` ของ calibrate ไม่ขึ้น | ต้องใช้ `opencv-python` (ไม่ใช่ `-headless`) และรันบนเครื่องที่มีหน้าจอ |
