"""DMA Scanner Lite — FastAPI Entrypoint."""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.routes import chart, health, options, stocks
from app.config import get_settings
from app.database.session import init_db
from app.services import upstox_market_client as upstox
from app.services.timezone_service import get_market_session_info
from app.services.upstox_feed_service import market_store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("dma_scanner_lite")


async def _snapshot_scheduler(interval_minutes: int) -> None:
    interval_sec = max(60, interval_minutes * 60)
    while True:
        now = datetime.now(timezone.utc).timestamp()
        wait = interval_sec - (now % interval_sec)
        await asyncio.sleep(wait)
        sess = get_market_session_info()
        if sess.get("is_market_open") and market_store.status == "LIVE":
            await options.capture_nifty_snapshot()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    init_db()
    logger.info("Starting %s v%s", settings.APP_NAME, __version__)

    if settings.UPSTOX_ACCESS_TOKEN.strip():
        check = upstox.inspect_access_token(settings.UPSTOX_ACCESS_TOKEN.strip())
        if check.get("valid"):
            market_store.authentication_status = "AUTHENTICATED"
            market_store.start()
        else:
            market_store.set_auth_failed(str(check.get("reason") or "Token expired"))

    snap_task = asyncio.create_task(
        _snapshot_scheduler(settings.SNAPSHOT_INTERVAL_MINUTES),
        name="lite-snapshot-scheduler",
    )
    yield
    snap_task.cancel()
    await asyncio.gather(snap_task, return_exceptions=True)
    await market_store.stop()


settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version=__version__,
    lifespan=lifespan,
    docs_url="/api/docs",
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api/v1")
app.include_router(options.router, prefix="/api/v1")
app.include_router(stocks.router, prefix="/api/v1")
app.include_router(chart.router, prefix="/api/v1")


@app.websocket("/ws/live-feed")
async def live_feed_websocket(websocket: WebSocket):
    """Single shared frontend WebSocket relaying batched Upstox V3 ticks."""
    await websocket.accept()
    market_store.clients.add(websocket)
    await websocket.send_text(json.dumps({"type": "status", **market_store.get_status()}))
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")
    except (WebSocketDisconnect, Exception):
        market_store.clients.discard(websocket)


frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
