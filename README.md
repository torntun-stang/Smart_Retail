<<<<<<< HEAD
# Smart Space & Energy Optimizer (Hackathon PoC)

> **AI-Powered CCTV Food Court Table Occupancy Detection & Dynamic HVAC Energy Automation**

A complete Proof of Concept (PoC) built for smart building energy efficiency and customer experience. It uses an AI Computer Vision pipeline (YOLOv8) to monitor food court table occupancy in real time via simulated or live CCTV RTSP feeds, serving live occupancy status to a React 2D floor plan dashboard and dynamically modulating HVAC power consumption to reduce carbon emissions and operational cost.

---

## 🏗️ Architecture Overview

```
                           +---------------------------+
                           |  CCTV Camera Feed (MP4)   |
                           +-------------+-------------+
                                         |
                                         v
+---------------------------------------------------------------------------------+
| PYTHON BACKEND (FastAPI + OpenCV + Ultralytics YOLOv8)                          |
|                                                                                 |
| 1. Model: YOLOv8n Pre-trained (Class 0: "Person")                               |
| 2. ROI Collision Logic:                                                         |
|    - Table 1 ROI: [100, 150, 420, 520]                                          |
|    - Table 2 ROI: [480, 150, 800, 520]                                          |
|    - Table 3 ROI: [860, 150, 1180, 520]                                         |
|    - Logic: Person Center (cx, cy) inside Table ROI -> "Occupied"               |
| 3. Energy Calculation: Dynamic HVAC load modulation based on occupancy rate     |
| 4. Streaming Endpoints:                                                         |
|    - GET /api/tables (JSON Status: {"Table_1": "Empty", ...})                   |
|    - GET /api/status (Comprehensive metrics & energy data)                      |
|    - WebSocket /ws (Bi-directional low-latency push stream)                     |
|    - GET /video_feed (MJPEG Live Stream with ROI & YOLO bounding boxes)         |
+----------------------------------------+----------------------------------------+
                                         |  JSON & WebSockets
                                         v
+---------------------------------------------------------------------------------+
| FRONTEND DASHBOARD (React 19 + Tailwind CSS + Lucide Icons)                     |
|                                                                                 |
| 1. 2D Floor Plan: Interactive food-court map with 3 Table UI elements           |
|    - Dynamic Color Coding: Green for "Empty", Red for "Occupied"                |
| 2. Energy Saving Status Widget: Real-time HVAC power reduction (-40% to 0%)     |
|    - Estimated Power (kW), Carbon Offset (kg CO2), Fan Mode, Temp Setpoint      |
| 3. Live CCTV Monitor: Real-time visual overlay with bounding boxes & ROIs       |
| 4. Dual Connection: Auto-reconnecting WebSocket + Polling fallback             |
+---------------------------------------------------------------------------------+
```

---

## 📁 Project Structure

```
smart_Retail/
├── backend/
│   ├── main.py                  # FastAPI server with YOLOv8 inference & ROI logic
│   ├── requirements.txt         # Python dependencies
│   ├── generate_demo_video.py   # Synthetic CCTV video generator script
│   └── sample_cctv.mp4          # 15s looping 720p CCTV test footage
│
├── smart-space-poc/             # React + Tailwind Frontend Web Application
│   ├── package.json             # NPM dependencies & scripts
│   ├── vite.config.js           # Vite build configuration
│   ├── index.html               # Main HTML entry
│   └── src/
│       ├── App.jsx              # Main dashboard: 2D Floor Plan + Energy Widget
│       ├── main.jsx             # React DOM entry point
│       └── index.css            # Tailwind CSS styling and theme
│
├── package.json                 # Root script runner for concurrent execution
├── start_all.bat                # 1-Click Windows batch launcher for both servers
└── README.md                    # Project documentation
```

---

## 🚀 Quick Start Guide

### Step 1: Install Python Backend Dependencies
Open a terminal in the `backend` folder:
```bash
cd backend
pip install -r requirements.txt
```

> **Note:** If you want to regenerate or customize the test CCTV video:
> ```bash
> python generate_demo_video.py
> ```

### Step 2: Install Frontend Dependencies
Open a terminal in the `smart-space-poc` folder:
```bash
cd smart-space-poc
npm install
```

---

## ⚡ Running Both Servers Concurrently

### Option A: One-Click Windows Batch File (Easiest)
Simply double-click or run:
```cmd
start_all.bat
```
This automatically opens two dedicated command windows:
1. **Backend Server** on `http://localhost:8000`
2. **Frontend App** on `http://localhost:5173`

---

### Option B: Two Separate Terminals

#### Terminal 1 (Backend):
```bash
cd backend
python main.py
```
*API is accessible at `http://localhost:8000` (Swagger docs at `http://localhost:8000/docs`).*

#### Terminal 2 (Frontend):
```bash
cd smart-space-poc
npm run dev
```
*Dashboard opens at `http://localhost:5173`.*

---

### Option C: Single Terminal via `npm run dev`
From the project root:
```bash
npm install -g concurrently   # or npm install
npm run dev
```

---

## 📡 API Reference

### 1. Table Occupancy Status
- **Endpoint:** `GET /api/tables`
- **Response Format:**
```json
{
  "Table_1": "Empty",
  "Table_2": "Occupied",
  "Table_3": "Occupied"
}
```

### 2. Comprehensive Status & HVAC Metrics
- **Endpoint:** `GET /api/status`
- **Response Format:**
```json
{
  "tables": {
    "Table_1": "Empty",
    "Table_2": "Occupied",
    "Table_3": "Occupied"
  },
  "occupied_count": 2,
  "total_tables": 3,
  "occupancy_rate_pct": 66.7,
  "total_persons_detected": 2,
  "fps": 24.5,
  "hvac_metrics": {
    "zone_a_power_reduction_pct": 15,
    "energy_status_text": "Zone A HVAC Power: Reduced by 15% due to moderate occupancy (2/3 tables)",
    "hvac_fan_mode": "Normal Mode (75% Speed)",
    "estimated_power_kw": 7.1,
    "co2_saved_kg": 5.4,
    "temperature_setpoint_c": 24.0
  },
  "last_updated": 1727712000.0
}
```

### 3. WebSocket Real-Time Stream
- **URL:** `ws://localhost:8000/ws`
- **Frequency:** Continuous push every 500ms containing latest tables & HVAC telemetry.

### 4. Live Visual CCTV Stream
- **URL:** `http://localhost:8000/video_feed`
- **Type:** Motion JPEG (`multipart/x-mixed-replace`) with live bounding boxes, center coordinates, and Green/Red table ROI boxes. Embeddable directly via `<img src="http://localhost:8000/video_feed" />`.

---

## 🎯 ROI & AI Logic Explanation

1. **YOLOv8 Detection:** Frames from the CCTV video stream are passed through `yolov8n.pt`, filtered strictly for class index `0` (`person`).
2. **Center Point Calculation:**
   $$\text{center\_x} = \frac{x_1 + x_2}{2}, \quad \text{center\_y} = \frac{y_1 + y_2}{2}$$
3. **Collision Check:**
   $$\text{Table is Occupied} \iff r_{x1} \le \text{center\_x} \le r_{x2} \quad \text{and} \quad r_{y1} \le \text{center\_y} \le r_{y2}$$
4. **Energy Curtailment Matrix:**
   - **0 / 3 Occupied:** 40% HVAC power reduction (Fan 35%, Setpoint 26°C)
   - **1 / 3 Occupied:** 25% HVAC power reduction (Fan 55%, Setpoint 25°C)
   - **2 / 3 Occupied:** 15% HVAC power reduction (Fan 75%, Setpoint 24°C)
   - **3 / 3 Occupied:** 0% reduction (Full capacity, Fan 95%, Setpoint 23°C)
=======
# Smart_Retail
>>>>>>> ba22e882209e71b73cfb130dfdb06e02dc65d3cc
