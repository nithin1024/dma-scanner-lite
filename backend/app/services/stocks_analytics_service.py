"""Centralized Stock Volume & Index Contribution Service for Top 7 Heavyweights & Banking Leaders.

Uses one shared market-data store (SharedMarketStore) and one deduplicated subscription set.
Fixes index point contribution:
    weighted_pct_pts = (weight_pct * price_change_pct) / 100
    index_point_contribution = prev_nifty_close * (weight_pct / 100) * (price_change_pct / 100)
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, time as dt_time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from app.services import upstox_market_client as upstox
from app.services.market_cache import shared_cache
from app.services.timezone_service import get_market_session_info
from app.services.upstox_feed_service import market_store

logger = logging.getLogger("stocks_analytics")
IST = ZoneInfo("Asia/Kolkata")

# Latest verified NIFTY 50 constituent weights (NSE Index Factsheet reference)
WEIGHT_SOURCE_DATE = "2026-11-30"
WEIGHT_SOURCE_LABEL = "NSE NIFTY 50 Factsheet Weights"

STOCK_META: Dict[str, Dict[str, Any]] = {
    "HDFCBANK": {"company_name": "HDFC Bank Ltd.", "weight_pct": 11.42, "sector": "Banking"},
    "RELIANCE": {"company_name": "Reliance Industries Ltd.", "weight_pct": 8.95, "sector": "Energy"},
    "ICICIBANK": {"company_name": "ICICI Bank Ltd.", "weight_pct": 8.15, "sector": "Banking"},
    "INFY": {"company_name": "Infosys Ltd.", "weight_pct": 5.85, "sector": "IT"},
    "BHARTIARTL": {"company_name": "Bharti Airtel Ltd.", "weight_pct": 4.18, "sector": "Telecom"},
    "LT": {"company_name": "Larsen & Toubro Ltd.", "weight_pct": 4.05, "sector": "Infrastructure"},
    "SBIN": {"company_name": "State Bank of India", "weight_pct": 3.22, "sector": "Banking"},
    "AXISBANK": {"company_name": "Axis Bank Ltd.", "weight_pct": 2.98, "sector": "Banking"},
    "KOTAKBANK": {"company_name": "Kotak Mahindra Bank Ltd.", "weight_pct": 2.45, "sector": "Banking"},
    "INDUSINDBK": {"company_name": "IndusInd Bank Ltd.", "weight_pct": 0.88, "sector": "Banking"},
}

TOP_7_SYMBOLS = sorted(
    ["HDFCBANK", "RELIANCE", "ICICIBANK", "INFY", "BHARTIARTL", "LT", "SBIN"],
    key=lambda s: STOCK_META[s]["weight_pct"],
    reverse=True,
)
BANKING_SYMBOLS = sorted(
    ["HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK", "INDUSINDBK"],
    key=lambda s: STOCK_META[s]["weight_pct"],
    reverse=True,
)
ALL_TRACKED_SYMBOLS = list(dict.fromkeys(TOP_7_SYMBOLS + BANKING_SYMBOLS))


async def _fetch_6_session_history(symbol: str, instrument_key: str) -> Dict[str, Any]:
    """Fetch and cache the previous 6 completed trading sessions (daily + 1m intraday for time-adjusted RVOL)."""
    sess = get_market_session_info()
    today_iso = datetime.now(IST).date().isoformat()
    cache_key = f"stock:hist6:{symbol}:{today_iso}"

    async def _load() -> Dict[str, Any]:
        today = datetime.now(IST).date()
        from_date = (today - timedelta(days=20)).isoformat()
        to_date = (today - timedelta(days=1)).isoformat()

        daily_raw: List[List[Any]] = []
        try:
            daily_raw = await upstox.get_historical_candles_v3(instrument_key, "days", "1", to_date, from_date)
        except Exception as exc:
            logger.warning("Daily history unavailable for %s: %s", symbol, exc)

        parsed_daily = [c for row in daily_raw if (c := upstox.parse_candle_row(row))]
        parsed_daily.sort(key=lambda c: c["trading_date"])
        # Exclude today if present; take last 6 completed sessions
        completed = [c for c in parsed_daily if c["trading_date"] < today_iso][-6:]

        sessions: List[Dict[str, Any]] = []
        for idx, c in enumerate(completed):
            prev_c = completed[idx - 1]["close"] if idx > 0 else c["open"]
            chg_pct = round(((c["close"] - prev_c) / prev_c) * 100.0, 2) if prev_c else 0.0
            sessions.append({
                "date": c["trading_date"],
                "volume": int(c["volume"]),
                "close": float(c["close"]),
                "price_change_pct": chg_pct,
            })

        avg_full_day = int(sum(s["volume"] for s in sessions) / len(sessions)) if sessions else None

        # Fetch 1m historical candles across the same date range for Time-Adjusted RVOL
        intraday_by_date_minute: Dict[str, List[Tuple[int, int]]] = {}
        time_adj_available = False
        if sessions:
            try:
                hist_from = sessions[0]["date"]
                hist_to = sessions[-1]["date"]
                m1_raw = await upstox.get_historical_candles_v3(instrument_key, "minutes", "1", hist_to, hist_from)
                for row in m1_raw:
                    c = upstox.parse_candle_row(row)
                    if not c:
                        continue
                    dt = datetime.fromtimestamp(c["time"], tz=IST)
                    mins_since_open = (dt.hour * 60 + dt.minute) - (9 * 60 + 15)
                    if 0 <= mins_since_open <= 375:
                        intraday_by_date_minute.setdefault(c["trading_date"], []).append((mins_since_open, int(c["volume"])))
                if len(intraday_by_date_minute) >= 3:
                    time_adj_available = True
            except Exception as exc:
                logger.debug("1m historical candles unavailable for %s: %s", symbol, exc)

        # Build cumulative volume curve per historical date keyed by minutes since 09:15 IST
        cum_curves: Dict[str, Dict[int, int]] = {}
        for d_iso, bars in intraday_by_date_minute.items():
            bars.sort(key=lambda x: x[0])
            running = 0
            curve: Dict[int, int] = {}
            for m, v in bars:
                running += v
                curve[m] = running
            cum_curves[d_iso] = curve

        return {
            "sessions": sessions,
            "avg_full_day_volume": avg_full_day,
            "prev_close": sessions[-1]["close"] if sessions else None,
            "cum_curves": cum_curves,
            "time_adj_available": time_adj_available,
        }

    # Cache for 4 hours (historical completed sessions don't change intraday)
    return await shared_cache.get_or_fetch(cache_key, 14400.0, _load)


def _compute_time_adjusted_avg(cum_curves: Dict[str, Dict[int, int]], mins_since_open: int) -> Optional[int]:
    if not cum_curves:
        return None
    target_min = max(0, min(375, mins_since_open))
    samples = []
    for curve in cum_curves.values():
        # Find latest cumulative volume at or before target_min
        val = None
        for m in sorted(curve.keys()):
            if m <= target_min:
                val = curve[m]
            else:
                break
        if val is not None:
            samples.append(val)
    if not samples:
        return None
    return int(sum(samples) / len(samples))


async def _get_previous_nifty_close() -> Optional[float]:
    tick = market_store.latest_ticks.get(upstox.NIFTY_INSTRUMENT_KEY)
    if tick and tick.get("close_price"):
        return float(tick["close_price"])

    async def _fetch() -> Optional[float]:
        try:
            quotes = await upstox.get_market_quotes([upstox.NIFTY_INSTRUMENT_KEY])
            for q in quotes.values():
                ohlc = q.get("ohlc") or {}
                if ohlc.get("close"):
                    return float(ohlc["close"])
                if q.get("last_price"):
                    return float(q["last_price"])
        except Exception:
            pass
        return None

    return await shared_cache.get_or_fetch("nifty:prev_close", 300.0, _fetch)


async def get_stocks_dashboard_data() -> Dict[str, Any]:
    """Fetch Top 7 Heavyweights and Banking Sector Leaders using ONE shared store and deduplicated feeds."""
    sess = get_market_session_info()
    now_ist = datetime.now(IST)
    mins_since_open = (now_ist.hour * 60 + now_ist.minute) - (9 * 60 + 15)
    if not sess["is_market_open"]:
        mins_since_open = 375  # Post-market / closed compares against full session

    symbol_keys: Dict[str, str] = {}
    for sym in ALL_TRACKED_SYMBOLS:
        k = upstox.instrument_key_for_symbol(sym)
        if k:
            symbol_keys[sym] = k

    # Ensure single deduplicated WS subscription across all tracked stocks
    await market_store.ensure_stock_subscriptions(symbol_keys.values())

    # If any stock lacks a live WS tick yet, do ONE batched REST quote call for missing keys only
    missing_keys = [k for k in symbol_keys.values() if k not in market_store.latest_ticks]
    rest_quotes: Dict[str, Any] = {}
    if missing_keys:
        try:
            raw_quotes = await upstox.get_market_quotes(missing_keys)
            for q_val in raw_quotes.values():
                if isinstance(q_val, dict) and q_val.get("instrument_token"):
                    rest_quotes[q_val["instrument_token"]] = q_val
        except Exception as exc:
            logger.warning("Batched stock quote fallback failed: %s", exc)

    # Fetch 6-session histories & previous NIFTY close concurrently
    hist_tasks = {
        sym: _fetch_6_session_history(sym, symbol_keys[sym])
        for sym in ALL_TRACKED_SYMBOLS
        if sym in symbol_keys
    }
    prev_nifty_task = _get_previous_nifty_close()
    hist_results = await asyncio.gather(*hist_tasks.values(), return_exceptions=True)
    prev_nifty_close = await prev_nifty_task

    hist_map: Dict[str, Dict[str, Any]] = {}
    for sym, res in zip(hist_tasks.keys(), hist_results):
        if isinstance(res, dict):
            hist_map[sym] = res
        else:
            hist_map[sym] = {"sessions": [], "avg_full_day_volume": None, "prev_close": None, "cum_curves": {}, "time_adj_available": False}

    # Build unified stock records keyed by symbol (guaranteed identical across both tables!)
    stock_records: Dict[str, Dict[str, Any]] = {}
    for sym in ALL_TRACKED_SYMBOLS:
        meta = STOCK_META[sym]
        key = symbol_keys.get(sym, "")
        tick = market_store.latest_ticks.get(key)
        rq = rest_quotes.get(key) or {}
        hist = hist_map.get(sym, {})

        ltp = tick.get("ltp") if tick else rq.get("last_price")
        prev_close = (
            (tick.get("close_price") if tick else None)
            or (rq.get("ohlc") or {}).get("close")
            or hist.get("prev_close")
        )
        session_vol = tick.get("volume") if tick else rq.get("volume")
        updated_ist = (tick.get("received_at_ist") if tick else None) or now_ist.strftime("%H:%M:%S IST")

        price_change = round(float(ltp) - float(prev_close), 2) if (ltp is not None and prev_close) else None
        price_change_pct = (
            round(((float(ltp) - float(prev_close)) / float(prev_close)) * 100.0, 2)
            if (ltp is not None and prev_close and float(prev_close) > 0)
            else None
        )

        weight_pct = meta["weight_pct"]
        weighted_pct_pts = (
            round((weight_pct * price_change_pct) / 100.0, 4)
            if price_change_pct is not None
            else None
        )
        index_point_contrib = (
            round(float(prev_nifty_close) * (weight_pct / 100.0) * (price_change_pct / 100.0), 2)
            if (prev_nifty_close and price_change_pct is not None)
            else None
        )

        avg_6_full = hist.get("avg_full_day_volume")
        full_day_rvol = (
            round(float(session_vol) / float(avg_6_full), 2)
            if (session_vol is not None and avg_6_full and avg_6_full > 0)
            else None
        )

        time_adj_avg = _compute_time_adjusted_avg(hist.get("cum_curves") or {}, mins_since_open)
        time_adj_rvol = (
            round(float(session_vol) / float(time_adj_avg), 2)
            if (session_vol is not None and time_adj_avg and time_adj_avg > 0)
            else None
        )
        rvol_unavailable_reason = (
            None if time_adj_rvol is not None
            else "Historical 1m intraday candles unavailable for same-time baseline"
        )

        # Build 6 historical bars + today's 7th live bar
        hist_bars = []
        for s in hist.get("sessions", []):
            rel = round(s["volume"] / avg_6_full, 2) if avg_6_full else None
            hist_bars.append({
                "date": s["date"],
                "volume": s["volume"],
                "price_change_pct": s["price_change_pct"],
                "relative_to_avg": rel,
                "is_today": False,
            })
        today_bar = {
            "date": now_ist.date().isoformat(),
            "volume": int(session_vol) if session_vol is not None else None,
            "price_change_pct": price_change_pct,
            "relative_to_avg": full_day_rvol,
            "is_today": True,
        }

        # Pre-open verified fields (never fabricated)
        pre_open = None
        if sess.get("is_pre_open_window"):
            pre_open = {
                "previous_close": prev_close,
                "indicative_open": ltp,
                "pre_open_change_pct": price_change_pct,
                "matched_volume": session_vol if (session_vol is not None and session_vol > 0) else None,
                "last_updated_ist": updated_ist,
            }

        stock_records[sym] = {
            "symbol": sym,
            "company_name": meta["company_name"],
            "sector": meta["sector"],
            "instrument_key": key,
            "weight_pct": weight_pct,
            "ltp": round(float(ltp), 2) if ltp is not None else None,
            "previous_close": round(float(prev_close), 2) if prev_close is not None else None,
            "price_change": price_change,
            "price_change_pct": price_change_pct,
            "session_volume": int(session_vol) if session_vol is not None else None,
            "interval_volumes": market_store.get_interval_volumes(key),
            "six_session_avg_volume": avg_6_full,
            "time_adjusted_avg_volume": time_adj_avg,
            "full_day_rvol": full_day_rvol,
            "time_adjusted_rvol": time_adj_rvol,
            "rvol_unavailable_reason": rvol_unavailable_reason,
            "volume_bars": hist_bars + [today_bar],
            "weighted_contribution_pct_pts": weighted_pct_pts,
            "index_point_contribution": index_point_contrib,
            "last_updated_ist": updated_ist,
            "source": "WS_LIVE" if tick else ("REST_QUOTE" if rq else "UNAVAILABLE"),
            "pre_open": pre_open,
        }

    def _build_group(symbols: List[str]) -> Dict[str, Any]:
        items = []
        for rank, sym in enumerate(symbols, start=1):
            rec = dict(stock_records[sym])
            rec["rank"] = rank
            items.append(rec)
        comb_weight = round(sum(i["weight_pct"] for i in items), 2)
        valid_contribs = [i["index_point_contribution"] for i in items if i["index_point_contribution"] is not None]
        comb_contrib = round(sum(valid_contribs), 2) if valid_contribs else None
        return {
            "combined_weight_pct": comb_weight,
            "combined_index_point_contribution": comb_contrib,
            "stocks": items,
        }

    return {
        "timestamp_ist": now_ist.strftime("%H:%M:%S IST"),
        "previous_nifty_close": prev_nifty_close,
        "weight_source_date": WEIGHT_SOURCE_DATE,
        "weight_source_label": WEIGHT_SOURCE_LABEL,
        "session_info": sess,
        "top7": _build_group(TOP_7_SYMBOLS),
        "banking": _build_group(BANKING_SYMBOLS),
    }
