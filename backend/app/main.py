"""
SmartSeat AI backend - FastAPI server.

Each camera zone (config/zones/*.json) runs its own OccupancyPipeline; all
pipelines share one person detector.

Endpoints
  GET  /api/status   full dashboard payload: {"site", "zones": [per-zone tables, summary,
                     history, stream info, HVAC], "queue", "updated_at"}
  GET  /api/tables   {"<zone_id>": {"<table_id>": "Empty" | "Occupied"}}
  GET  /api/history  occupancy density per time bucket, per zone (?zone=A for one zone)
  WS   /ws           pushes the /api/status payload every 0.5 s
  GET  /video_feed   MJPEG stream with table ROIs and person boxes drawn on it (?zone=A, default: first zone)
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
from .detector import SharedPersonDetector
from .pipeline import OccupancyPipeline
from .queueing import QueuePipeline, load_queue_config
from .zones import load_zone_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")

STATIC_DIR = Path(__file__).parent / "static"
WS_PUSH_INTERVAL_SEC = 0.5
STREAM_POLL_SEC = 1 / 30


@asynccontextmanager
async def lifespan(app: FastAPI):
    detector = SharedPersonDetector(settings)
    zones = [load_zone_config(path) for path in settings.zone_configs]
    if len({z.id for z in zones}) != len(zones):
        raise ValueError("Zone ids must be unique across ZONE_CONFIGS")
    pipelines = {z.id: OccupancyPipeline(settings, z, detector) for z in zones}
    queue = QueuePipeline(settings, load_queue_config(settings.queue_config), detector)
    for pipeline in (*pipelines.values(), queue):
        pipeline.start()
    app.state.zones = pipelines
    app.state.queue = queue
    yield
    for pipeline in (queue, *pipelines.values()):
        pipeline.stop()


app = FastAPI(
    title="SmartSeat AI API",
    description="Real-time CCTV table occupancy detection for retail / food-court zones",
    version="2.0.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def _zones(app: FastAPI) -> dict[str, OccupancyPipeline]:
    return app.state.zones


def _pipeline(request: Request, zone: str | None) -> OccupancyPipeline:
    zones = _zones(request.app)
    if zone is None:
        return next(iter(zones.values()))
    if zone not in zones:
        raise HTTPException(status_code=404, detail=f"Unknown zone: {zone}")
    return zones[zone]


def _queue(request: Request) -> QueuePipeline:
    return request.app.state.queue


def _full_status(app: FastAPI) -> dict:
    zones = [p.status() for p in _zones(app).values()]
    stamps = [z["updated_at"] for z in zones if z["updated_at"]]
    return {
        "site": {"name": zones[0]["site"]["name"]},
        "zones": zones,
        "queue": app.state.queue.status(),
        "updated_at": max(stamps) if stamps else None,
    }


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
    return {zid: p.table_statuses() for zid, p in _zones(request.app).items()}


@app.get("/api/history")
def get_history(request: Request, zone: str | None = None):
    if zone is not None:
        return _pipeline(request, zone).history.snapshot()
    return {zid: p.history.snapshot() for zid, p in _zones(request.app).items()}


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
async def video_feed(request: Request, zone: str | None = None):
    return _mjpeg(_pipeline(request, zone))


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
