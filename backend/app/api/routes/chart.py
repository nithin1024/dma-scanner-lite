"""On-demand Chart Candles endpoint (loaded only when user clicks a stock or option LTP)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi import APIRouter, HTTPException, Query
from app.services import upstox_market_client as upstox

router = APIRouter(prefix="/chart", tags=["On-Demand Chart"])
IST = ZoneInfo("Asia/Kolkata")


@router.get("/candles")
async def get_chart_candles(
    instrument_key: str = Query(..., description="Upstox instrument key or stock symbol"),
    interval: str = Query("5", description="Candle interval in minutes: 1, 5, 15, 30"),
):
    key = instrument_key.strip()
    if "|" not in key:
        mapped = upstox.instrument_key_for_symbol(key)
        if not mapped:
            raise HTTPException(status_code=404, detail=f"Unknown symbol: {instrument_key}")
        key = mapped

    valid_intervals = {"1": ("minutes", "1"), "5": ("minutes", "5"), "15": ("minutes", "15"), "30": ("minutes", "30")}
    unit, iv = valid_intervals.get(interval, ("minutes", "5"))

    today = datetime.now(IST).date()
    from_date = (today - timedelta(days=5)).isoformat()
    to_date = today.isoformat()

    try:
        intraday_raw, hist_raw = [], []
        try:
            intraday_raw = await upstox.get_intraday_candles_v3(key, unit, iv)
        except Exception:
            pass
        try:
            hist_raw = await upstox.get_historical_candles_v3(key, unit, iv, to_date, from_date)
        except Exception:
            pass

        by_time = {}
        for row in hist_raw + intraday_raw:
            c = upstox.parse_candle_row(row)
            if c:
                by_time[c["time"]] = c

        candles = [by_time[t] for t in sorted(by_time.keys())][-250:]
        return {
            "instrument_key": key,
            "interval": f"{iv}m",
            "candles": candles,
            "count": len(candles),
        }
    except upstox.UpstoxApiError as exc:
        raise HTTPException(status_code=exc.status_code or 503, detail=exc.message)
