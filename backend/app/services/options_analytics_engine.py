"""Options Analytics Engine for DMA Scanner Lite.

Implements:
- Exact Buildup Pattern & Quant Score (-4 to +4) with selectable comparison intervals
- Full-chain OI PCR, Volume PCR, Max Pain, and conditional Net Gamma Exposure
- Dynamic Support/Resistance (S1, S2, R1, R2) incorporating OI, OI change, premium change, volume, buildup & ATM distance
- On-demand Strategy Payoff, Market Regime, and Alerts for lazy-loaded tabs
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

INTERVAL_LOOKBACK_SECONDS = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "30m": 1800,
}


def classify_option_pattern_and_score(
    price_change: Optional[float],
    oi_change: Optional[float],
    is_call: bool,
) -> Tuple[str, str, int]:
    """Classify buildup pattern & score (-2 to +2) per Section 8 specification.

    Returns (buildup_name, pattern_code, score).
    """
    if price_change is None or oi_change is None:
        return "Unavailable", "N/A", 0

    p_chg = float(price_change)
    o_chg = float(oi_change)

    # Handle zero or insignificant changes as Neutral rather than assigning false buildup signals
    if abs(p_chg) < 0.05 or abs(o_chg) < 1:
        return "Neutral", "NEUT", 0

    if p_chg > 0 and o_chg > 0:
        # Increasing Premium + Increasing OI -> Long Buildup (LB)
        return "Long Buildup", "LB", (2 if is_call else -2)
    elif p_chg < 0 and o_chg > 0:
        # Decreasing Premium + Increasing OI -> Short Buildup (SB)
        return "Short Buildup", "SB", (-2 if is_call else 2)
    elif p_chg > 0 and o_chg < 0:
        # Increasing Premium + Decreasing OI -> Short Covering (SC)
        return "Short Covering", "SC", (2 if is_call else -2)
    else:
        # Decreasing Premium + Decreasing OI -> Long Unwinding (LU)
        return "Long Unwinding", "LU", (-2 if is_call else 2)


def get_market_view(total_score: int) -> str:
    if total_score >= 4:
        return "Strong Bullish"
    elif total_score >= 2:
        return "Bullish"
    elif total_score <= -4:
        return "Strong Bearish"
    elif total_score <= -2:
        return "Bearish"
    return "Neutral / Confusion"


def _score_sr_candidate(
    row: Dict[str, Any],
    side: str,
    max_oi: float,
    spot: float,
    strike_step: float,
) -> float:
    """Compute composite strength score (0-100) using OI, OI change, premium change, volume, buildup & ATM distance."""
    leg = row.get(side) or {}
    oi = float(leg.get("oi") or 0.0)
    if oi <= 0 or max_oi <= 0:
        return 0.0

    oi_change = float(leg.get("oi_change") or 0.0)
    volume = float(leg.get("volume") or 0.0)
    code = leg.get("pattern_code") or "N/A"
    strike = float(row["strike_price"])

    # 1. OI concentration (0 - 45)
    oi_component = 45.0 * (oi / max_oi)

    # 2. OI change & buildup alignment (0 - 30)
    # For Support (PE) and Resistance (CE), Short Buildup (SB) confirms option writers defending the level.
    buildup_component = 12.0
    if code == "SB" and oi_change > 0:
        buildup_component = 28.0
    elif code == "LB" and oi_change > 0:
        buildup_component = 16.0
    elif code in ("SC", "LU") and oi_change < 0:
        buildup_component = 4.0

    # 3. Volume confirmation (0 - 15)
    vol_ratio = min(1.0, volume / max(oi, 1.0))
    vol_component = 15.0 * vol_ratio

    # 4. Distance from spot (0 - 10)
    steps_away = abs(strike - spot) / max(strike_step, 50.0)
    dist_component = max(0.0, 10.0 - steps_away * 1.1)

    return round(min(99.0, max(1.0, oi_component + buildup_component + vol_component + dist_component)), 1)


def calculate_dynamic_support_resistance(
    all_rows: List[Dict[str, Any]],
    spot: float,
    strike_step: float,
    updated_ist: str,
) -> Dict[str, Any]:
    """Compute S1, S2, R1, R2 dynamically using OI, OI change, premium change, volume, buildup & distance."""
    put_candidates = [r for r in all_rows if r["strike_price"] <= spot and (r["pe"].get("oi") or 0) > 0]
    call_candidates = [r for r in all_rows if r["strike_price"] >= spot and (r["ce"].get("oi") or 0) > 0]

    max_pe_oi = max((float(r["pe"].get("oi") or 0) for r in put_candidates), default=0.0)
    max_ce_oi = max((float(r["ce"].get("oi") or 0) for r in call_candidates), default=0.0)

    def _build_card(row: Optional[Dict[str, Any]], side: str, score: float, reason: str) -> Optional[Dict[str, Any]]:
        if not row:
            return None
        leg = row[side]
        return {
            "strike": row["strike_price"],
            "total_oi": leg.get("oi"),
            "oi_change": leg.get("oi_change"),
            "ltp": leg.get("ltp"),
            "price_change": leg.get("change"),
            "volume": leg.get("volume"),
            "buildup": leg.get("buildup") or "N/A",
            "pattern_code": leg.get("pattern_code") or "N/A",
            "strength_score": score,
            "last_updated_ist": updated_ist,
            "reason": reason,
        }

    # Score all candidates
    scored_puts = sorted(
        [(r, _score_sr_candidate(r, "pe", max_pe_oi, spot, strike_step)) for r in put_candidates],
        key=lambda x: x[1],
        reverse=True,
    )
    scored_calls = sorted(
        [(r, _score_sr_candidate(r, "ce", max_ce_oi, spot, strike_step)) for r in call_candidates],
        key=lambda x: x[1],
        reverse=True,
    )

    s1_pair = scored_puts[0] if scored_puts else None
    s2_pair = next(((r, sc) for r, sc in scored_puts[1:] if s1_pair and r["strike_price"] < s1_pair[0]["strike_price"]), None)

    r1_pair = scored_calls[0] if scored_calls else None
    r2_pair = next(((r, sc) for r, sc in scored_calls[1:] if r1_pair and r["strike_price"] > r1_pair[0]["strike_price"]), None)

    s1 = _build_card(s1_pair[0], "pe", s1_pair[1], "Primary Put writer support (OI + buildup + proximity)") if s1_pair else None
    s2 = _build_card(s2_pair[0], "pe", s2_pair[1], "Secondary Put support strictly below S1") if s2_pair else None
    r1 = _build_card(r1_pair[0], "ce", r1_pair[1], "Primary Call writer resistance (OI + buildup + proximity)") if r1_pair else None
    r2 = _build_card(r2_pair[0], "ce", r2_pair[1], "Secondary Call resistance strictly above R1") if r2_pair else None

    return {
        "r2": r2,
        "r1": r1,
        "s1": s1,
        "s2": s2,
        "disclaimer": "Analytical estimates based on OI, OI change, premium movement, volume & ATM distance; not guaranteed levels.",
    }


def calculate_max_pain(strikes: List[float], raw_chain: List[Dict[str, Any]]) -> Dict[str, Any]:
    observed_oi = 0.0
    for item in raw_chain:
        for side in ("call_options", "put_options"):
            oi = ((item.get(side) or {}).get("market_data") or {}).get("oi")
            if oi is not None:
                observed_oi += float(oi)

    if observed_oi <= 0 or not strikes:
        return {"max_pain_strike": None, "payout_table": [], "observed_oi": 0}

    payout_table = []
    for settle in strikes:
        ce_payout = sum(
            float(((r.get("call_options") or {}).get("market_data") or {}).get("oi") or 0) * max(0.0, settle - float(r["strike_price"]))
            for r in raw_chain
        )
        pe_payout = sum(
            float(((r.get("put_options") or {}).get("market_data") or {}).get("oi") or 0) * max(0.0, float(r["strike_price"]) - settle)
            for r in raw_chain
        )
        payout_table.append({
            "hypothetical_expiry_price": settle,
            "ce_payout": round(ce_payout, 2),
            "pe_payout": round(pe_payout, 2),
            "total_payout": round(ce_payout + pe_payout, 2),
        })

    min_row = min(payout_table, key=lambda x: x["total_payout"])
    return {
        "max_pain_strike": min_row["hypothetical_expiry_price"],
        "payout_table": payout_table,
        "observed_oi": observed_oi,
    }


def calculate_net_gex(raw_chain: List[Dict[str, Any]], spot: float, lot_size: Optional[int]) -> Optional[float]:
    """Return Net Gamma Exposure only when reliable gamma, OI, and lot_size inputs are present."""
    if not spot or spot <= 0 or not lot_size or lot_size <= 0:
        return None
    total_gex = 0.0
    valid_legs = 0
    for item in raw_chain:
        for side, sign in (("call_options", 1.0), ("put_options", -1.0)):
            opt = item.get(side) or {}
            oi = (opt.get("market_data") or {}).get("oi")
            gamma = (opt.get("option_greeks") or {}).get("gamma")
            if oi is not None and gamma is not None and float(oi) > 0 and float(gamma) > 0:
                valid_legs += 1
                total_gex += sign * float(oi) * float(gamma) * (spot ** 2) * 0.01
    if valid_legs < 4:
        return None
    return round(total_gex / 1e7, 2)  # In Cr equivalent


def calculate_strategy_payoff(
    spot: float,
    atm_strike: float,
    step: float,
    strategy_name: str,
    rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """On-demand Strategy Simulator payoff curve for Tab 6."""
    by_strike = {float(r["strike_price"]): r for r in rows}

    def _ltp(strike: float, side: str) -> float:
        r = by_strike.get(strike)
        if not r:
            # Find nearest
            if not rows:
                return 0.0
            r = min(rows, key=lambda x: abs(x["strike_price"] - strike))
        return float((r.get(side) or {}).get("ltp") or 0.0)

    legs: List[Dict[str, Any]] = []
    s = atm_strike
    if strategy_name == "Long Straddle":
        legs = [
            {"type": "CE", "action": "BUY", "strike": s, "premium": _ltp(s, "ce")},
            {"type": "PE", "action": "BUY", "strike": s, "premium": _ltp(s, "pe")},
        ]
    elif strategy_name == "Short Straddle":
        legs = [
            {"type": "CE", "action": "SELL", "strike": s, "premium": _ltp(s, "ce")},
            {"type": "PE", "action": "SELL", "strike": s, "premium": _ltp(s, "pe")},
        ]
    elif strategy_name == "Iron Condor":
        legs = [
            {"type": "PE", "action": "SELL", "strike": s - step, "premium": _ltp(s - step, "pe")},
            {"type": "PE", "action": "BUY", "strike": s - 2 * step, "premium": _ltp(s - 2 * step, "pe")},
            {"type": "CE", "action": "SELL", "strike": s + step, "premium": _ltp(s + step, "ce")},
            {"type": "CE", "action": "BUY", "strike": s + 2 * step, "premium": _ltp(s + 2 * step, "ce")},
        ]
    else:  # Bull Call Spread
        legs = [
            {"type": "CE", "action": "BUY", "strike": s, "premium": _ltp(s, "ce")},
            {"type": "CE", "action": "SELL", "strike": s + 2 * step, "premium": _ltp(s + 2 * step, "ce")},
        ]

    min_x = atm_strike - 8 * step
    max_x = atm_strike + 8 * step
    curve = []
    x = min_x
    while x <= max_x:
        pnl = 0.0
        for leg in legs:
            intrinsic = max(0.0, x - leg["strike"]) if leg["type"] == "CE" else max(0.0, leg["strike"] - x)
            leg_pnl = (intrinsic - leg["premium"]) if leg["action"] == "BUY" else (leg["premium"] - intrinsic)
            pnl += leg_pnl
        curve.append({"price": x, "pnl": round(pnl, 2)})
        x += step

    pnls = [pt["pnl"] for pt in curve]
    return {
        "strategy": strategy_name,
        "legs": legs,
        "max_profit": max(pnls) if pnls else 0.0,
        "max_loss": min(pnls) if pnls else 0.0,
        "curve": curve,
    }
