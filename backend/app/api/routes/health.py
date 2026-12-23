from datetime import datetime, timezone
from fastapi import APIRouter
from sqlalchemy import text
from app import __version__
from app.config import get_settings
from app.database.session import SessionLocal
from app.services.upstox_feed_service import market_store

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("")
async def check_health():
    settings = get_settings()
    db_status = "HEALTHY"
    try:
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
        finally:
            db.close()
    except Exception:
        db_status = "UNAVAILABLE"

    feed = market_store.get_status()
    return {
        "status": "HEALTHY" if db_status == "HEALTHY" else "DEGRADED",
        "app_name": settings.APP_NAME,
        "version": __version__,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "database_status": db_status,
        "feed": feed,
    }
