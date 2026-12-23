"""IST Timezone & NSE Trading Session / Holiday Service."""

from datetime import datetime, date, timedelta, time as dt_time
from zoneinfo import ZoneInfo
from typing import Dict, Any, Optional

IST_TZ = ZoneInfo("Asia/Kolkata")
UTC_TZ = ZoneInfo("UTC")

# Official NSE Equity/F&O Trading Holidays (2025-2027) in YYYY-MM-DD (IST)
NSE_HOLIDAYS: Dict[str, str] = {
    "2025-02-26": "Mahashivratri",
    "2025-03-14": "Holi",
    "2025-03-31": "Id-Ul-Fitr (Ramzan Id)",
    "2025-04-10": "Shri Mahavir Jayanti",
    "2025-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2025-04-18": "Good Friday",
    "2025-05-01": "Maharashtra Day",
    "2025-08-15": "Independence Day",
    "2025-08-27": "Ganesh Chaturthi",
    "2025-10-02": "Mahatma Gandhi Jayanti / Dussehra",
    "2025-10-21": "Diwali Laxmi Pujan",
    "2025-10-22": "Diwali-Balipratipada",
    "2025-11-05": "Prakash Gurpurb Sri Guru Nanak Dev",
    "2025-12-25": "Christmas",
    "2026-01-15": "Municipal Corporation Election (Maharashtra)",
    "2026-01-26": "Republic Day",
    "2026-03-03": "Holi",
    "2026-03-26": "Shri Ram Navami",
    "2026-03-31": "Shri Mahavir Jayanti",
    "2026-04-03": "Good Friday",
    "2026-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2026-05-01": "Maharashtra Day",
    "2026-05-28": "Bakri Id",
    "2026-06-26": "Muharram",
    "2026-09-14": "Ganesh Chaturthi",
    "2026-10-02": "Mahatma Gandhi Jayanti",
    "2026-10-20": "Dussehra",
    "2026-11-10": "Diwali-Balipratipada",
    "2026-11-24": "Prakash Gurpurb Sri Guru Nanak Dev",
    "2026-12-25": "Christmas",
    "2027-01-26": "Republic Day",
    "2027-03-26": "Good Friday",
    "2027-08-15": "Independence Day",
    "2027-10-02": "Mahatma Gandhi Jayanti",
    "2027-12-25": "Christmas",
}


def is_nse_trading_day(d: date) -> bool:
    if d.weekday() >= 5:
        return False
    return d.isoformat() not in NSE_HOLIDAYS


def previous_nse_trading_day(d: date) -> date:
    cur = d - timedelta(days=1)
    while not is_nse_trading_day(cur):
        cur -= timedelta(days=1)
    return cur


def next_nse_trading_day(d: date) -> date:
    cur = d + timedelta(days=1)
    while not is_nse_trading_day(cur):
        cur += timedelta(days=1)
    return cur


def get_market_session_info(now_ist: Optional[datetime] = None) -> Dict[str, Any]:
    """Authoritative IST NSE equity/F&O market state, pre-open 09:00-09:15 & holiday awareness."""
    now = now_ist.astimezone(IST_TZ) if now_ist else datetime.now(IST_TZ)
    today = now.date()
    today_iso = today.isoformat()
    holiday_name = NSE_HOLIDAYS.get(today_iso)
    is_weekend = today.weekday() >= 5
    is_trading = is_nse_trading_day(today)
    t = now.time()

    if not is_trading:
        latest_completed = previous_nse_trading_day(today)
        prior_completed = previous_nse_trading_day(latest_completed)
        next_open_dt = datetime.combine(next_nse_trading_day(today), dt_time(9, 15), tzinfo=IST_TZ)
        reason = f"Holiday ({holiday_name})" if holiday_name else "Weekend"
        return {
            "session_state": "MARKET_CLOSED",
            "display_label": f"Market Closed – {reason}",
            "is_market_open": False,
            "is_pre_open_window": False,
            "is_premarket_tracking_active": False,
            "is_post_market": False,
            "is_holiday": bool(holiday_name),
            "holiday_name": holiday_name,
            "is_weekend": is_weekend,
            "current_ist_iso": now.isoformat(),
            "current_ist_formatted": now.strftime("%d %b %Y, %I:%M:%S %p IST"),
            "active_or_latest_session_iso": latest_completed.isoformat(),
            "active_or_latest_session_formatted": latest_completed.strftime("%d %b %Y"),
            "previous_session_iso": prior_completed.isoformat(),
            "previous_session_formatted": prior_completed.strftime("%d %b %Y"),
            "next_open_ist": next_open_dt.strftime("%d %b %Y, 09:15 AM IST"),
        }

    prev_day = previous_nse_trading_day(today)
    if t < dt_time(9, 0):
        session_state = "PRE_OPEN_SCHEDULED"
        label = "Market Closed – Pre-Open at 09:00 AM IST"
        latest_completed = prev_day
        prior_completed = previous_nse_trading_day(prev_day)
        next_open = datetime.combine(today, dt_time(9, 15), tzinfo=IST_TZ)
    elif dt_time(9, 0) <= t < dt_time(9, 15):
        session_state = "PRE_OPEN"
        label = "NSE Pre-Open Session (09:00–09:15 IST)"
        latest_completed = prev_day
        prior_completed = previous_nse_trading_day(prev_day)
        next_open = datetime.combine(today, dt_time(9, 15), tzinfo=IST_TZ)
    elif dt_time(9, 15) <= t <= dt_time(15, 30):
        session_state = "LIVE"
        label = "NSE Live Trading Session (09:15–15:30 IST)"
        latest_completed = today
        prior_completed = prev_day
        next_open = datetime.combine(today, dt_time(9, 15), tzinfo=IST_TZ)
    else:
        session_state = "MARKET_CLOSED"
        label = "Market Closed – Post-Market (Last Session Data)"
        latest_completed = today
        prior_completed = prev_day
        next_open = datetime.combine(next_nse_trading_day(today), dt_time(9, 15), tzinfo=IST_TZ)

    return {
        "session_state": session_state,
        "display_label": label,
        "is_market_open": session_state == "LIVE",
        "is_pre_open_window": dt_time(9, 0) <= t < dt_time(9, 15),
        "is_premarket_tracking_active": dt_time(9, 0) <= t < dt_time(9, 15),
        "is_post_market": t > dt_time(15, 30),
        "is_holiday": False,
        "holiday_name": None,
        "is_weekend": False,
        "current_ist_iso": now.isoformat(),
        "current_ist_formatted": now.strftime("%d %b %Y, %I:%M:%S %p IST"),
        "active_or_latest_session_iso": latest_completed.isoformat(),
        "active_or_latest_session_formatted": latest_completed.strftime("%d %b %Y"),
        "previous_session_iso": prior_completed.isoformat(),
        "previous_session_formatted": prior_completed.strftime("%d %b %Y"),
        "next_open_ist": next_open.strftime("%d %b %Y, 09:15 AM IST"),
    }
