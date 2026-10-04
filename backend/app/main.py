"""
SmartSeat AI backend - FastAPI server.

Endpoints
  GET  /api/status   full dashboard payload (tables, summary, history, stream info, HVAC)
  GET  /api/tables   {"<table_id>": "Empty" | "Occupied"}
  GET  /api/history  occupancy density per time bucket
  WS   /ws           pushes the /api/status payload every 0.5 s
  GET  /video_feed   MJPEG stream with table ROIs and person boxes drawn on it
  GET  /view         standalone HTML page showing the CCTV stream
  GET  /api/queue    queue length / estimated wait from the queue video (also in /api/status and /ws as "queue")
  POST /api/queue/source  {"id": "seq27"} switch the queue video
  GET  /queue_feed   MJPEG stream of the active queue video with the queue zone and people boxes
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from .config import settings
from .pipeline import OccupancyPipeline
from .queueing import QueuePipeline, load_queue_config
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

    frame_size, queue_videos = load_queue_config(settings.queue_config)
    queue = QueuePipeline(settings, frame_size, queue_videos)
    queue.start()
    app.state.queue = queue
    yield
    queue.stop()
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


def _queue(request: Request) -> QueuePipeline:
    return request.app.state.queue


def _full_status(app: FastAPI) -> dict:
    return {**app.state.pipeline.status(), "queue": app.state.queue.status()}


class QueueSource(BaseModel):
    id: str


@app.get("/", include_in_schema=False)
def root(request: Request):
    accept = request.headers.get("accept", "")
    if "text/html" in accept and "application/json" not in accept:
        return FileResponse(STATIC_DIR / "view.html")
    return {
        "service": "SmartSeat AI",
        "status": "online",
        "endpoints": ["/api/status", "/api/tables", "/api/history", "/api/queue", "/ws", "/video_feed", "/queue_feed", "/view", "/docs"],
    }


@app.get("/view", include_in_schema=False)
def cctv_view():
    return FileResponse(STATIC_DIR / "view.html")


@app.get("/api/status")
def get_status(request: Request):
    return _full_status(request.app)


@app.get("/api/tables")
def get_tables(request: Request):
    return _pipeline(request).table_statuses()


@app.get("/api/history")
def get_history(request: Request):
    return _pipeline(request).history.snapshot()


@app.get("/api/queue")
def get_queue(request: Request):
    return _queue(request).status()


@app.post("/api/queue/source")
def set_queue_source(body: QueueSource, request: Request):
    queue = _queue(request)
    if not queue.select(body.id):
        raise HTTPException(status_code=404, detail=f"Unknown queue video: {body.id}")
    return queue.status()


def _mjpeg(pipeline) -> StreamingResponse:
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


@app.get("/video_feed")
async def video_feed(request: Request):
    return _mjpeg(_pipeline(request))


@app.get("/queue_feed")
async def queue_feed(request: Request):
    return _mjpeg(_queue(request))


@app.websocket("/ws")
async def websocket_status(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            await websocket.send_json(_full_status(websocket.app))
            await asyncio.sleep(WS_PUSH_INTERVAL_SEC)
    except WebSocketDisconnect:
        pass
