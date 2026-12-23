"""Options Chain, Support/Resistance, Snapshots & Lazy-Tab Endpoints."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Response

from app.database.session import SessionLocal
from app.models.option_snapshot import OptionChainSnapshotModel
from app.services import upstox_market_client as upstox
from app.services.options_analytics_engine import (
    INTERVAL_LOOKBACK_SECONDS,
    calculate_dynamic_support_resistance,
    calculate_max_pain,
    calculate_net_gex,
    calculate_strategy_payoff,
    classify_option_pattern_and_score,
    get_market_view,
)
from app.services.timezone_service import get_market_session_info
from app.services.upstox_feed_service import market_store

logger = logging.getLogger("options_routes")
router = APIRouter(prefix="/options", tags=["Options Chain & Analytics"])
IST = ZoneInfo("Asia/Kolkata")


@router.get("/auth-status")
async def upstox_auth_status() -> Dict[str, Any]:
    token_check = upstox.inspect_access_token()
    if not token_check["present"]:
        return {"authenticated": False, "status": "MISSING_TOKEN", "feed": market_store.get_status()}
    if not token_check["valid"]:
        market_store.set_auth_failed(str(token_check.get("reason") or "Token expired"))
        return {"authenticated": False, "status": "TOKEN_EXPIRED", "error": token_check.get("reason"), "feed": market_store.get_status()}

    if market_store.authentication_status == "AUTHENTICATED":
        return {"authenticated": True, "status": "CONNECTED", "feed": market_store.get_status()}

    verification = await upstox.verify_market_data_access()
    if verification.get("authenticated"):
        market_store.authentication_status = "AUTHENTICATED"
        market_store.last_error = None
        market_store.start()
        return {"authenticated": True, "status": "CONNECTED", "feed": market_store.get_status()}

    return {
        "authenticated": False,
        "status": verification.get("status", "UNAVAILABLE"),
        "error": verification.get("message"),
        "feed": market_store.get_status(),
    }


@router.get("/expiries")
async def get_expiries(symbol: str = Query("NIFTY")) -> Dict[str, Any]:
    key = upstox.instrument_key_for_symbol(symbol.upper())
    if not key:
        raise HTTPException(status_code=404, detail=f"No Upstox instrument key for {symbol.upper()}")
    try:
        contracts = await upstox.get_option_contracts(key)
        expiries = upstox.unique_expiries(contracts)
        return {
            "symbol": symbol.upper(),
            "instrument_key": key,
            "expiries": expiries,
            "verified_contract_count": len(contracts),
        }
    except upstox.UpstoxApiError as exc:
        if exc.status_code in (401, 403):
            market_store.set_auth_failed(exc.message)
        raise HTTPException(status_code=exc.status_code or 503, detail=exc.message)


@router.get("/snapshots")
async def list_snapshots(symbol: str = Query("NIFTY")) -> Dict[str, Any]:
    db = SessionLocal()
    try:
        rows = (
            db.query(
                OptionChainSnapshotModel.captured_at,
                OptionChainSnapshotModel.expiry,
                OptionChainSnapshotModel.spot_price,
                OptionChainSnapshotModel.oi_pcr,
            )
            .filter(OptionChainSnapshotModel.underlying == symbol.upper())
            .order_by(OptionChainSnapshotModel.captured_at.desc())
            .limit(100)
            .all()
        )
        snapshots = []
        for r in rows:
            dt_ist = r[0].astimezone(IST) if r[0].tzinfo else r[0].replace(tzinfo=timezone.utc).astimezone(IST)
            snapshots.append({
                "captured_at": r[0].isoformat(),
                "display_time": dt_ist.strftime("%d %b %Y, %I:%M %p IST"),
                "expiry": r[1],
                "spot_price": r[2],
                "oi_pcr": r[3],
            })
        return {"symbol": symbol.upper(), "total_snapshots": len(snapshots), "snapshots": snapshots}
    finally:
        db.close()


async def build_chain_payload(
    symbol: str = "NIFTY",
    strike_range: int = 5,
    expiry: Optional[str] = None,
    analysis_interval: str = "5m",
    subscribe_ws: bool = True,
) -> Dict[str, Any]:
    key = upstox.instrument_key_for_symbol(symbol.upper())
    if not key:
        raise HTTPException(status_code=404, detail=f"No Upstox instrument key for {symbol.upper()}")

    contracts = await upstox.get_option_contracts(key)
    market_store.authentication_status = "AUTHENTICATED"
    market_store.start()

    expiries = upstox.unique_expiries(contracts)
    selected = expiry or (expiries[0] if expiries else None)
    if not selected or selected not in expiries:
        raise HTTPException(status_code=400, detail="Selected expiry not found in Upstox option contracts")

    raw = await upstox.get_option_chain(key, selected)
    if not raw:
        raise HTTPException(status_code=404, detail="Upstox returned no option chain data")

    now_ist = datetime.now(IST)
    now_ist_str = now_ist.strftime("%H:%M:%S IST")
    now_iso = now_ist.isoformat()
    sess = get_market_session_info(now_ist)

    # Prefer live WS spot tick if fresher than REST
    spot_tick = market_store.latest_ticks.get(key)
    spot = float(spot_tick["ltp"]) if (spot_tick and spot_tick.get("ltp")) else float(raw[0]["underlying_spot_price"])

    strikes = sorted({float(item["strike_price"]) for item in raw})
    strike_step = min((b - a for a, b in zip(strikes, strikes[1:])), default=50.0)
    atm_index = min(range(len(strikes)), key=lambda i: abs(strikes[i] - spot))
    atm_strike = strikes[atm_index]

    if strike_range <= 0:
        kept_strikes = set(strikes)
    else:
        lower = max(0, atm_index - strike_range)
        upper = min(len(strikes), atm_index + strike_range + 1)
        kept_strikes = set(strikes[lower:upper])

    # Full-chain totals (always computed on ALL strikes for selected expiry)
    total_call_oi = 0.0
    total_put_oi = 0.0
    total_call_vol = 0
    total_put_vol = 0
    total_call_oi_chg = 0.0
    total_put_oi_chg = 0.0

    lookback_sec = INTERVAL_LOOKBACK_SECONDS.get(analysis_interval)
    comparison_source = "prev_session_close" if analysis_interval == "prev_close" else "prev_session_close_fallback"

    all_built_rows: List[Dict[str, Any]] = []
    visible_rows: List[Dict[str, Any]] = []

    for item in sorted(raw, key=lambda x: float(x["strike_price"])):
        strike = float(item["strike_price"])
        is_atm = strike == atm_strike
        row: Dict[str, Any] = {"strike_price": strike, "is_atm": is_atm}

        ce_score = 0
        pe_score = 0
        ce_code = "N/A"
        pe_code = "N/A"

        for name, side, is_call in (("ce", "call_options", True), ("pe", "put_options", False)):
            option = item.get(side) or {}
            inst_key = option.get("instrument_key")
            market = option.get("market_data") or {}
            greeks = option.get("option_greeks") or {}

            # Overlay live WS tick if available
            ws_tick = market_store.latest_ticks.get(inst_key) if inst_key else None
            ltp = ws_tick.get("ltp") if (ws_tick and ws_tick.get("ltp") is not None) else market.get("ltp")
            oi = ws_tick.get("oi") if (ws_tick and ws_tick.get("oi") is not None) else market.get("oi")
            volume = ws_tick.get("volume") if (ws_tick and ws_tick.get("volume") is not None) else market.get("volume")
            iv = ws_tick.get("iv") if (ws_tick and ws_tick.get("iv") is not None) else greeks.get("iv")
            ws_greeks = (ws_tick.get("greeks") if ws_tick else None) or {}
            delta = ws_greeks.get("delta") if ws_greeks.get("delta") is not None else greeks.get("delta")
            gamma = ws_greeks.get("gamma") if ws_greeks.get("gamma") is not None else greeks.get("gamma")
            theta = ws_greeks.get("theta") if ws_greeks.get("theta") is not None else greeks.get("theta")
            vega = ws_greeks.get("vega") if ws_greeks.get("vega") is not None else greeks.get("vega")

            prev_oi = market.get("prev_oi")
            prev_close = market.get("close_price")

            # Synchronized interval comparison
            ref_pair = market_store.get_option_reference(inst_key, lookback_sec) if (inst_key and lookback_sec) else None
            if ref_pair is not None and ltp is not None and oi is not None:
                price_change = round(float(ltp) - ref_pair[0], 2)
                oi_change = float(oi) - ref_pair[1]
                comparison_source = f"intraday_{analysis_interval}"
            else:
                price_change = round(float(ltp) - float(prev_close), 2) if (ltp is not None and prev_close is not None) else None
                oi_change = (float(oi) - float(prev_oi)) if (oi is not None and prev_oi is not None) else None

            if oi is not None:
                if is_call:
                    total_call_oi += float(oi)
                else:
                    total_put_oi += float(oi)
            if volume is not None:
                if is_call:
                    total_call_vol += int(volume)
                else:
                    total_put_vol += int(volume)
            if oi is not None and prev_oi is not None:
                day_oi_chg = float(oi) - float(prev_oi)
                if is_call:
                    total_call_oi_chg += day_oi_chg
                else:
                    total_put_oi_chg += day_oi_chg

            buildup, code, leg_score = classify_option_pattern_and_score(price_change, oi_change, is_call=is_call)
            if is_call:
                ce_score, ce_code = leg_score, code
            else:
                pe_score, pe_code = leg_score, code

            classification = (
                "ITM" if (strike < spot if is_call else strike > spot)
                else "OTM" if (strike > spot if is_call else strike < spot)
                else "ATM"
            )

            row[name] = {
                "instrument_key": inst_key,
                "ltp": round(float(ltp), 2) if ltp is not None else None,
                "change": price_change,
                "change_pct": round((price_change / float(prev_close)) * 100.0, 2) if (price_change is not None and prev_close not in (None, 0)) else None,
                "previous_close": prev_close,
                "oi": oi,
                "previous_oi": prev_oi,
                "oi_change": oi_change,
                "volume": volume,
                "iv": round(float(iv), 2) if iv is not None else None,
                "delta": round(float(delta), 3) if delta is not None else None,
                "gamma": gamma,
                "theta": round(float(theta), 2) if theta is not None else None,
                "vega": round(float(vega), 2) if vega is not None else None,
                "classification": classification,
                "buildup": buildup,
                "pattern_code": code,
                "score": leg_score,
            }

        total_score = ce_score + pe_score
        row["quant_score"] = total_score
        row["total_score"] = total_score
        row["market_view"] = get_market_view(total_score)
        row["ce_pattern_code"] = ce_code
        row["ce_score"] = ce_score
        row["pe_pattern_code"] = pe_code
        row["pe_score"] = pe_score

        all_built_rows.append(row)
        if strike in kept_strikes:
            visible_rows.append(row)

    if subscribe_ws:
        visible_keys = [
            leg.get("instrument_key")
            for r in visible_rows
            for leg in (r.get("ce"), r.get("pe"))
            if leg and leg.get("instrument_key")
        ]
        await market_store.set_option_subscriptions(key, visible_keys)

    contract = next((c for c in contracts if c.get("expiry") == selected), {})
    lot_size = contract.get("lot_size")

    max_pain_data = calculate_max_pain(strikes, raw)
    sr_data = calculate_dynamic_support_resistance(all_built_rows, spot, strike_step, now_ist_str)
    net_gex = calculate_net_gex(raw, spot, lot_size)

    oi_pcr = round(total_put_oi / total_call_oi, 2) if total_call_oi > 0 else None
    vol_pcr = round(total_put_vol / total_call_vol, 2) if total_call_vol > 0 else None

    atm_row = next((r for r in all_built_rows if r["is_atm"]), None)
    atm_ivs = [
        float(v)
        for v in (
            (atm_row.get("ce") or {}).get("iv") if atm_row else None,
            (atm_row.get("pe") or {}).get("iv") if atm_row else None,
        )
        if v is not None
    ]

    return {
        "symbol": symbol.upper(),
        "instrument_key": key,
        "expiry": selected,
        "available_expiries": expiries,
        "spot_price": round(spot, 2),
        "atm_strike": atm_strike,
        "lot_size": lot_size,
        "strike_step": strike_step,
        "analysis_interval": analysis_interval,
        "comparison_source": comparison_source,
        "rows": visible_rows,
        "totals": {
            "total_call_oi": total_call_oi,
            "total_put_oi": total_put_oi,
            "total_call_volume": total_call_vol,
            "total_put_volume": total_put_vol,
            "total_call_oi_change": total_call_oi_chg,
            "total_put_oi_change": total_put_oi_chg,
            "oi_pcr": oi_pcr,
            "vol_pcr": vol_pcr,
            "atm_quant_score": atm_row["quant_score"] if atm_row else 0,
            "market_direction": atm_row["market_view"] if atm_row else "Neutral / Confusion",
        },
        "exposures": {
            "atm_iv_pct": round(sum(atm_ivs) / len(atm_ivs), 2) if atm_ivs else None,
            "net_gex_cr": net_gex,
        },
        "max_pain": max_pain_data,
        "support_resistance": sr_data,
        "data_status": "LIVE" if sess["is_market_open"] else "MARKET_CLOSED",
        "server_timestamp_ist": now_ist_str,
        "received_timestamp": now_iso,
        "session_info": sess,
        "feed_status": market_store.get_status(),
    }


@router.get("/chain")
async def get_option_chain(
    symbol: str = Query("NIFTY"),
    strike_range: int = Query(5, ge=0, le=50, description="Strikes above/below ATM (0 = All)"),
    expiry: Optional[str] = Query(None),
    analysis_interval: str = Query("5m", description="1m, 5m, 15m, 30m, prev_close"),
    snapshot_time: Optional[str] = Query(None),
    response: Response = Response(),
) -> Dict[str, Any]:
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"

    if snapshot_time:
        db = SessionLocal()
        try:
            snap_dt = datetime.fromisoformat(snapshot_time.replace("Z", "+00:00"))
            rec = (
                db.query(OptionChainSnapshotModel)
                .filter(
                    OptionChainSnapshotModel.underlying == symbol.upper(),
                    OptionChainSnapshotModel.captured_at == snap_dt,
                )
                .first()
            )
            if not rec:
                raise HTTPException(status_code=404, detail="Historical snapshot not found")
            payload = json.loads(rec.payload_json)
            payload["data_status"] = "HISTORICAL_SNAPSHOT"
            payload["snapshot_time"] = snapshot_time
            return payload
        finally:
            db.close()

    try:
        return await build_chain_payload(
            symbol=symbol,
            strike_range=strike_range,
            expiry=expiry,
            analysis_interval=analysis_interval,
            subscribe_ws=True,
        )
    except upstox.UpstoxApiError as exc:
        if exc.status_code in (401, 403):
            market_store.set_auth_failed(exc.message)
        raise HTTPException(status_code=exc.status_code or 503, detail=exc.message)


@router.get("/strategy-payoff")
async def get_strategy_payoff(
    symbol: str = Query("NIFTY"),
    expiry: Optional[str] = Query(None),
    strategy: str = Query("Long Straddle"),
) -> Dict[str, Any]:
    payload = await build_chain_payload(symbol=symbol, strike_range=10, expiry=expiry, subscribe_ws=False)
    return calculate_strategy_payoff(
        spot=payload["spot_price"],
        atm_strike=payload["atm_strike"],
        step=payload["strike_step"] or 50.0,
        strategy_name=strategy,
        rows=payload["rows"],
    )


async def capture_nifty_snapshot() -> None:
    """Save a lightweight periodic snapshot for Past Snapshots mode."""
    try:
        payload = await build_chain_payload(symbol="NIFTY", strike_range=10, subscribe_ws=False)
        sr = payload.get("support_resistance") or {}
        totals = payload.get("totals") or {}
        rec = OptionChainSnapshotModel(
            captured_at=datetime.now(timezone.utc),
            underlying="NIFTY",
            expiry=payload["expiry"],
            spot_price=payload["spot_price"],
            atm_strike=payload["atm_strike"],
            oi_pcr=totals.get("oi_pcr"),
            vol_pcr=totals.get("vol_pcr"),
            max_pain=(payload.get("max_pain") or {}).get("max_pain_strike"),
            s1_strike=(sr.get("s1") or {}).get("strike"),
            s2_strike=(sr.get("s2") or {}).get("strike"),
            r1_strike=(sr.get("r1") or {}).get("strike"),
            r2_strike=(sr.get("r2") or {}).get("strike"),
            payload_json=json.dumps(payload),
        )
        db = SessionLocal()
        try:
            db.add(rec)
            db.commit()
        finally:
            db.close()
    except Exception as exc:
        logger.warning("Snapshot capture skipped: %s", exc)
