"""Official Upstox V2/V3 REST Client for DMA Scanner Lite.

Tokens remain strictly on the backend and are never logged or exposed.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx

from app.config import get_settings
from app.services.market_cache import shared_cache

logger = logging.getLogger("upstox_market_client")
IST = ZoneInfo("Asia/Kolkata")

API_V2 = "https://api.upstox.com/v2"
API_V3 = "https://api.upstox.com/v3"

NIFTY_INSTRUMENT_KEY = "NSE_INDEX|Nifty 50"
BANKNIFTY_INSTRUMENT_KEY = "NSE_INDEX|Nifty Bank"

INDEX_KEYS = {
    "NIFTY": NIFTY_INSTRUMENT_KEY,
    "NIFTY 50": NIFTY_INSTRUMENT_KEY,
    "NIFTY50": NIFTY_INSTRUMENT_KEY,
    "BANKNIFTY": BANKNIFTY_INSTRUMENT_KEY,
    "BANK NIFTY": BANKNIFTY_INSTRUMENT_KEY,
}

_SHARED_HTTP_CLIENT: Optional[httpx.AsyncClient] = None
_AUTH_FAILED_TOKEN: Optional[str] = None
_AUTH_FAILED_REASON: Optional[str] = None
_AUTH_FAILED_AT: float = 0.0
_NSE_INSTRUMENT_CACHE: Dict[str, str] = {}


def _get_http_client() -> httpx.AsyncClient:
    global _SHARED_HTTP_CLIENT
    if _SHARED_HTTP_CLIENT is None or _SHARED_HTTP_CLIENT.is_closed:
        _SHARED_HTTP_CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(10.0, connect=5.0),
            limits=httpx.Limits(max_connections=30, max_keepalive_connections=15),
        )
    return _SHARED_HTTP_CLIENT


class UpstoxApiError(Exception):
    def __init__(self, status_code: int, message: str, endpoint: str):
        super().__init__(message)
        self.status_code = status_code
        self.endpoint = endpoint
        self.message = message


def _access_token() -> str:
    return (get_settings().UPSTOX_ACCESS_TOKEN or "").strip()


def inspect_access_token(token: Optional[str] = None) -> Dict[str, Any]:
    """Inspect JWT expiry locally without network overhead or logging secrets."""
    tok = (token if token is not None else _access_token()).strip()
    if not tok:
        return {"present": False, "valid": False, "expired": False, "reason": "MISSING_TOKEN", "expires_at": None}

    if _AUTH_FAILED_TOKEN == tok and (time.monotonic() - _AUTH_FAILED_AT) < 300:
        return {
            "present": True,
            "valid": False,
            "expired": True,
            "reason": _AUTH_FAILED_REASON or "UPSTOX_AUTH_REJECTED",
            "expires_at": None,
        }

    parts = tok.split(".")
    if len(parts) == 3:
        try:
            padded = parts[1] + ("=" * (-len(parts[1]) % 4))
            claims = json.loads(base64.b64decode(padded).decode("utf-8"))
            exp = claims.get("exp")
            if isinstance(exp, (int, float)):
                now_ts = time.time()
                exp_iso = datetime.fromtimestamp(exp, tz=timezone.utc).isoformat()
                if exp <= now_ts:
                    return {
                        "present": True,
                        "valid": False,
                        "expired": True,
                        "reason": f"Upstox access token expired at {exp_iso}",
                        "expires_at": exp_iso,
                    }
                return {
                    "present": True,
                    "valid": True,
                    "expired": False,
                    "reason": "OK",
                    "expires_at": exp_iso,
                    "seconds_remaining": int(exp - now_ts),
                }
        except Exception:
            pass
    return {"present": True, "valid": True, "expired": False, "reason": "OPAQUE_TOKEN", "expires_at": None}


def mark_auth_failed(token: str, reason: str) -> None:
    global _AUTH_FAILED_TOKEN, _AUTH_FAILED_REASON, _AUTH_FAILED_AT
    _AUTH_FAILED_TOKEN = token
    _AUTH_FAILED_REASON = reason
    _AUTH_FAILED_AT = time.monotonic()


def clear_auth_failure_cache() -> None:
    global _AUTH_FAILED_TOKEN, _AUTH_FAILED_REASON, _AUTH_FAILED_AT
    _AUTH_FAILED_TOKEN = None
    _AUTH_FAILED_REASON = None
    _AUTH_FAILED_AT = 0.0


def auth_headers() -> Dict[str, str]:
    token = _access_token()
    if not token:
        raise UpstoxApiError(401, "Upstox access token is not configured", "local-env")
    check = inspect_access_token(token)
    if not check["valid"]:
        raise UpstoxApiError(401, str(check["reason"]), "token-validation")
    return {"Accept": "application/json", "Authorization": f"Bearer {token}"}


def _get_nse_instrument_cache() -> Dict[str, str]:
    global _NSE_INSTRUMENT_CACHE
    if _NSE_INSTRUMENT_CACHE:
        return _NSE_INSTRUMENT_CACHE
    cache_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "nse_instruments_master.json")
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                _NSE_INSTRUMENT_CACHE = data
        except Exception as exc:
            logger.warning("Failed to load nse_instruments_master.json: %s", exc)
    return _NSE_INSTRUMENT_CACHE


def instrument_key_for_symbol(symbol: str) -> Optional[str]:
    clean = symbol.strip().upper()
    if clean in INDEX_KEYS:
        return INDEX_KEYS[clean]
    entry = _get_nse_instrument_cache().get(clean)
    if isinstance(entry, dict):
        return entry.get("instrument_key")
    if isinstance(entry, str):
        return entry
    return None


async def _get(url: str, params: Optional[Dict[str, Any]] = None) -> Any:
    headers = auth_headers()
    client = _get_http_client()
    try:
        response = await client.get(url, headers=headers, params=params)
    except httpx.TimeoutException as exc:
        raise UpstoxApiError(504, "Upstox API request timed out", url) from exc
    except httpx.RequestError as exc:
        raise UpstoxApiError(503, f"Upstox network error: {exc}", url) from exc

    if response.status_code == 429:
        raise UpstoxApiError(429, "Upstox API rate limit reached", url)
    if response.status_code in (401, 403):
        mark_auth_failed(_access_token(), f"Upstox authentication rejected ({response.status_code})")
        raise UpstoxApiError(response.status_code, f"Upstox token expired or unauthorized ({response.status_code})", url)

    try:
        payload = response.json()
    except ValueError as exc:
        raise UpstoxApiError(response.status_code, "Upstox returned non-JSON response", url) from exc

    if response.status_code >= 400 or payload.get("status") == "error":
        errors = payload.get("errors") or []
        detail = errors[0].get("message") if errors and isinstance(errors[0], dict) else payload.get("message")
        raise UpstoxApiError(response.status_code, detail or f"Upstox HTTP {response.status_code}", url)

    return payload.get("data")


async def authorize_market_data_feed_v3() -> str:
    data = await _get(f"{API_V3}/feed/market-data-feed/authorize")
    uri = data.get("authorized_redirect_uri") if isinstance(data, dict) else None
    if not uri:
        raise UpstoxApiError(502, "Upstox V3 feed authorize did not return WebSocket URI", "/v3/feed/market-data-feed/authorize")
    return uri


async def verify_market_data_access() -> Dict[str, Any]:
    token_check = inspect_access_token()
    if not token_check["present"]:
        return {"authenticated": False, "status": "MISSING_TOKEN", "message": "Token not configured"}
    if not token_check["valid"]:
        return {"authenticated": False, "status": "FAILED", "message": token_check["reason"]}
    try:
        await authorize_market_data_feed_v3()
        return {"authenticated": True, "status": "AUTHENTICATED", "endpoint": "/v3/feed/market-data-feed/authorize"}
    except UpstoxApiError as exc:
        return {"authenticated": False, "status": "FAILED" if exc.status_code in (401, 403) else "UNAVAILABLE", "message": exc.message}


async def get_option_contracts(instrument_key: str, expiry_date: Optional[str] = None) -> List[Dict[str, Any]]:
    cache_key = f"upstox:contracts:{instrument_key}:{expiry_date or 'all'}"
    params: Dict[str, Any] = {"instrument_key": instrument_key}
    if expiry_date:
        params["expiry_date"] = expiry_date

    async def _fetch() -> List[Dict[str, Any]]:
        data = await _get(f"{API_V2}/option/contract", params=params)
        return data if isinstance(data, list) else []

    return await shared_cache.get_or_fetch(cache_key, 900.0, _fetch)


def unique_expiries(contracts: List[Dict[str, Any]]) -> List[str]:
    return sorted({c["expiry"] for c in contracts if c.get("expiry")})


async def get_option_chain(instrument_key: str, expiry_date: str) -> List[Dict[str, Any]]:
    cache_key = f"upstox:chain:{instrument_key}:{expiry_date}"

    async def _fetch() -> List[Dict[str, Any]]:
        data = await _get(
            f"{API_V2}/option/chain",
            params={"instrument_key": instrument_key, "expiry_date": expiry_date},
        )
        return data if isinstance(data, list) else []

    return await shared_cache.get_or_fetch(cache_key, 25.0, _fetch)


async def get_market_quotes(instrument_keys: List[str]) -> Dict[str, Any]:
    if not instrument_keys:
        return {}
    joined = ",".join(instrument_keys)
    cache_key = f"upstox:quotes:{hash(joined)}"

    async def _fetch() -> Dict[str, Any]:
        data = await _get(f"{API_V2}/market-quote/quotes", params={"instrument_key": joined})
        return data if isinstance(data, dict) else {}

    return await shared_cache.get_or_fetch(cache_key, 5.0, _fetch)


async def get_historical_candles_v3(
    instrument_key: str,
    unit: str,
    interval: str,
    to_date: str,
    from_date: str,
) -> List[List[Any]]:
    cache_key = f"upstox:hist:{instrument_key}:{unit}:{interval}:{from_date}:{to_date}"
    encoded = quote(instrument_key, safe="")
    url = f"{API_V3}/historical-candle/{encoded}/{unit}/{interval}/{to_date}/{from_date}"

    async def _fetch() -> List[List[Any]]:
        data = await _get(url)
        candles = data.get("candles") if isinstance(data, dict) else None
        return candles if isinstance(candles, list) else []

    return await shared_cache.get_or_fetch(cache_key, 1800.0, _fetch)


async def get_intraday_candles_v3(
    instrument_key: str,
    unit: str = "minutes",
    interval: str = "1",
) -> List[List[Any]]:
    cache_key = f"upstox:intraday:{instrument_key}:{unit}:{interval}"
    encoded = quote(instrument_key, safe="")
    url = f"{API_V3}/historical-candle/intraday/{encoded}/{unit}/{interval}"

    async def _fetch() -> List[List[Any]]:
        data = await _get(url)
        candles = data.get("candles") if isinstance(data, dict) else None
        return candles if isinstance(candles, list) else []

    return await shared_cache.get_or_fetch(cache_key, 45.0, _fetch)


def parse_candle_row(row: List[Any]) -> Optional[Dict[str, Any]]:
    if not isinstance(row, (list, tuple)) or len(row) < 6:
        return None
    try:
        ts_raw = str(row[0])
        dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        return {
            "time": int(dt.timestamp()),
            "time_iso": dt.astimezone(IST).isoformat(),
            "trading_date": dt.astimezone(IST).date().isoformat(),
            "open": float(row[1]),
            "high": float(row[2]),
            "low": float(row[3]),
            "close": float(row[4]),
            "volume": int(row[5]),
            "oi": int(row[6]) if len(row) > 6 and row[6] is not None else None,
        }
    except (TypeError, ValueError):
        return None
