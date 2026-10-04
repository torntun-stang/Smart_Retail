"""
SmartSeat AI backend - FastAPI server.

Endpoints
  GET  /api/status   full dashboard payload (tables, summary, history, stream info, HVAC)
  GET  /api/tables   {"<table_id>": "Empty" | "Occupied"}
  GET  /api/history  occupancy density per time bucket
  WS   /ws           pushes the /api/status payload every 0.5 s
  GET  /video_feed   MJPEG stream with table ROIs and person boxes drawn on it
  GET  /view         standalone HTML page showing the CCTV stream
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse

from .config import settings
from .pipeline import OccupancyPipeline
from .zones import load_zone_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")

STATIC_DIR = Path(__file__).parent / "static"
WS_PUSH_INTERVAL_SEC = 0.5
STREAM_POLL_SEC = 1 / 30


@asynccontextmanager
async def lifespan(app: FastAPI):
    zone = load_zone_config(settings.table_config)
    pipeline = OccupancyPipeline(settings, zone)
    pipeline.start()
    app.state.pipeline = pipeline
    yield
    pipeline.stop()


app = FastAPI(
    title="SmartSeat AI API",
    description="Real-time CCTV table occupancy detection for retail / food-court zones",
    version="2.0.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def _pipeline(request: Request) -> OccupancyPipeline:
    return request.app.state.pipeline


@app.get("/", include_in_schema=False)
def root(request: Request):
    accept = request.headers.get("accept", "")
    if "text/html" in accept and "application/json" not in accept:
        return FileResponse(STATIC_DIR / "view.html")
    return {
        "service": "SmartSeat AI",
        "status": "online",
        "endpoints": ["/api/status", "/api/tables", "/api/history", "/ws", "/video_feed", "/view", "/docs"],
    }


@app.get("/view", include_in_schema=False)
def cctv_view():
    return FileResponse(STATIC_DIR / "view.html")


@app.get("/api/status")
def get_status(request: Request):
    return _pipeline(request).status()


@app.get("/api/tables")
def get_tables(request: Request):
    return _pipeline(request).table_statuses()


@app.get("/api/history")
def get_history(request: Request):
    return _pipeline(request).history.snapshot()


@app.get("/video_feed")
async def video_feed(request: Request):
    pipeline = _pipeline(request)

    async def frames():
        last_seq = -1
        while True:
            seq, jpeg = pipeline.latest_jpeg()
            if jpeg is not None and seq != last_seq:
                last_seq = seq
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            await asyncio.sleep(STREAM_POLL_SEC)

    return StreamingResponse(
        frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )


@app.websocket("/ws")
async def websocket_status(websocket: WebSocket):
    await websocket.accept()
    pipeline: OccupancyPipeline = websocket.app.state.pipeline
    try:
        while True:
            await websocket.send_json(pipeline.status())
            await asyncio.sleep(WS_PUSH_INTERVAL_SEC)
    except WebSocketDisconnect:
        pass
