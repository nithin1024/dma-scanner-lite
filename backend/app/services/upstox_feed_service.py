"""Centralized Upstox Market Data Feed V3 Service & Shared In-Memory Market Store.

Architecture:
Upstox Market Data Feed (Protobuf) -> decode_feed -> SharedMarketStore -> Batched Frontend WS (300ms)
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import deque
from datetime import datetime, time as dt_time, timezone
from typing import Any, Deque, Dict, Iterable, List, Optional, Set, Tuple
from uuid import uuid4
from zoneinfo import ZoneInfo

import websockets

from app.config import get_settings
from app.proto import MarketDataFeed_pb2
from app.services import upstox_market_client as rest
from app.services.timezone_service import get_market_session_info

logger = logging.getLogger("upstox_feed")
IST = ZoneInfo("Asia/Kolkata")

INTERVAL_SECONDS = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "30m": 1800,
}


def _iso_milliseconds(value: Any) -> Optional[str]:
    if value in (None, 0, ""):
        return None
    try:
        return datetime.fromtimestamp(int(value) / 1000, timezone.utc).isoformat()
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def _ist_hms(value_ms: Any) -> Optional[str]:
    if value_ms in (None, 0, ""):
        return None
    try:
        return datetime.fromtimestamp(int(value_ms) / 1000, timezone.utc).astimezone(IST).strftime("%H:%M:%S IST")
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def decode_feed(payload: bytes) -> Dict[str, Any]:
    """Decode binary Upstox V3 FeedResponse protobuf into JSON-safe normalized ticks."""
    response = MarketDataFeed_pb2.FeedResponse()
    response.ParseFromString(payload)
    current_ms = int(response.currentTs) if response.currentTs else int(time.time() * 1000)
    normalized: Dict[str, Any] = {}

    for instrument_key, feed in response.feeds.items():
        kind = feed.WhichOneof("FeedUnion")
        source = None
        if kind == "ltpc":
            source = feed.ltpc
        elif kind == "firstLevelWithGreeks":
            source = feed.firstLevelWithGreeks.ltpc
        elif kind == "fullFeed":
            full_kind = feed.fullFeed.WhichOneof("FullFeedUnion")
            if full_kind == "marketFF":
                source = feed.fullFeed.marketFF.ltpc
            elif full_kind == "indexFF":
                source = feed.fullFeed.indexFF.ltpc
        if source is None:
            continue

        tick: Dict[str, Any] = {
            "instrument_key": instrument_key,
            "ltp": float(source.ltp) if source.ltp else None,
            "close_price": float(source.cp) if source.cp else None,
            "last_trade_time": int(source.ltt) if source.ltt else None,
            "last_trade_quantity": int(source.ltq) if source.ltq else None,
            "current_ts": current_ms,
            "exchange_timestamp": _iso_milliseconds(source.ltt),
            "exchange_timestamp_ist": _ist_hms(source.ltt),
            "server_timestamp": _iso_milliseconds(current_ms),
            "server_timestamp_ist": _ist_hms(current_ms),
            "received_at": datetime.now(timezone.utc).isoformat(),
            "received_at_ist": datetime.now(IST).strftime("%H:%M:%S IST"),
            "feed_type": MarketDataFeed_pb2.Type.Name(response.type),
            "request_mode": MarketDataFeed_pb2.RequestMode.Name(feed.requestMode),
        }

        full = None
        if kind == "fullFeed":
            ff = feed.fullFeed
            if ff.WhichOneof("FullFeedUnion") == "marketFF":
                full = ff.marketFF
            elif ff.WhichOneof("FullFeedUnion") == "indexFF":
                full = ff.indexFF
        elif kind == "firstLevelWithGreeks":
            full = feed.firstLevelWithGreeks

        if full is not None:
            present_fields = {field.name for field, _ in full.ListFields()}
            if "vtt" in present_fields:
                tick["volume"] = int(full.vtt)
            if "oi" in present_fields:
                tick["oi"] = float(full.oi)
            if "iv" in present_fields:
                tick["iv"] = float(full.iv)
            greeks = getattr(full, "optionGreeks", None)
            if greeks is not None and "optionGreeks" in present_fields:
                provided_greeks = {field.name for field, _ in greeks.ListFields()}
                tick["greeks"] = {
                    name: getattr(greeks, name)
                    for name in ("delta", "gamma", "theta", "vega", "rho")
                    if name in provided_greeks
                }
            ohlc = getattr(full, "marketOHLC", None)
            if ohlc is not None:
                tick["ohlc"] = [
                    {
                        "interval": row.interval,
                        "open": row.open,
                        "high": row.high,
                        "low": row.low,
                        "close": row.close,
                        "volume": int(row.vol),
                        "timestamp": int(row.ts),
                    }
                    for row in ohlc.ohlc
                ]

        normalized[instrument_key] = tick
    return normalized


class SharedMarketStore:
    """Centralized Upstox V3 WebSocket manager & deduplicated in-memory market store."""

    def __init__(self) -> None:
        self.clients: Set[Any] = set()
        self.latest_ticks: Dict[str, Dict[str, Any]] = {}
        self._dirty_keys: Set[str] = set()

        # Separate subscription groups so changing option expiry/strikes never drops stock subscriptions
        self._option_keys: Set[str] = set()
        self._stock_keys: Set[str] = set()
        self._index_keys: Set[str] = {rest.NIFTY_INSTRUMENT_KEY}
        self._active_keys: Set[str] = set()

        # Intraday history for option buildup interval comparisons (1m, 5m, 15m, 30m)
        # instrument_key -> deque of (epoch_s, ltp, oi)
        self._option_history: Dict[str, Deque[Tuple[int, float, float]]] = {}

        # Volume interval boundary tracking: instrument_key -> {interval -> (bucket_start_s, start_cum_vol, prev_bucket_vol)}
        self._vol_buckets: Dict[str, Dict[str, Tuple[int, int, Optional[int]]]] = {}
        self._session_date_iso: Optional[str] = None

        self.status: str = "DISCONNECTED"
        self.connection_state: str = "DISCONNECTED"
        self.authentication_status: str = "UNVERIFIED"
        self.protobuf_status: str = "IDLE"
        self.last_error: Optional[str] = None
        self.last_feed_received_at: Optional[str] = None
        self.last_feed_received_ist: Optional[str] = None
        self.last_exchange_ts_ist: Optional[str] = None
        self.last_server_ts_ist: Optional[str] = None
        self.reconnect_attempts: int = 0
        self.ws_messages_received: int = 0

        self._ws: Optional[Any] = None
        self._ws_task: Optional[asyncio.Task] = None
        self._broadcast_task: Optional[asyncio.Task] = None
        self._running: bool = False
        self._sub_lock = asyncio.Lock()

    def _all_desired_keys(self) -> Set[str]:
        return self._index_keys | self._option_keys | self._stock_keys

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        if self._ws_task is None or self._ws_task.done():
            self._ws_task = asyncio.create_task(self._run_ws_loop(), name="upstox-ws-v3")
        if self._broadcast_task is None or self._broadcast_task.done():
            self._broadcast_task = asyncio.create_task(self._run_broadcast_loop(), name="frontend-ws-batcher")

    async def stop(self) -> None:
        self._running = False
        for task in (self._ws_task, self._broadcast_task):
            if task and not task.done():
                task.cancel()
        if self._ws is not None:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None
        self.status = "DISCONNECTED"
        self.connection_state = "DISCONNECTED"

    def set_auth_failed(self, reason: str) -> None:
        self.authentication_status = "FAILED"
        self.status = "TOKEN_EXPIRED"
        self.connection_state = "AUTHENTICATION_FAILED"
        self.last_error = reason

    async def set_option_subscriptions(self, index_key: str, option_keys: Iterable[str]) -> None:
        """Replace active option subscriptions when underlying/expiry/strike range changes."""
        async with self._sub_lock:
            self._index_keys = {index_key}
            new_opt = {k for k in option_keys if k}
            self._option_keys = new_opt
            await self._sync_upstream_subscriptions()

    async def ensure_stock_subscriptions(self, stock_keys: Iterable[str]) -> None:
        """Add stock keys once (deduplicated across Top 7 and Banking tables)."""
        async with self._sub_lock:
            new_stocks = {k for k in stock_keys if k}
            if not new_stocks.issubset(self._stock_keys):
                self._stock_keys |= new_stocks
                await self._sync_upstream_subscriptions()

    async def _sync_upstream_subscriptions(self) -> None:
        desired = self._all_desired_keys()
        max_subs = get_settings().UPSTOX_MAX_FULL_SUBSCRIPTIONS
        if len(desired) > max_subs:
            desired = set(list(desired)[:max_subs])

        to_unsub = sorted(self._active_keys - desired)
        to_sub = sorted(desired - self._active_keys)

        if self._ws is not None and self.connection_state == "CONNECTED":
            try:
                if to_unsub:
                    await self._send_ws_command("unsub", to_unsub, mode="full")
                if to_sub:
                    await self._send_ws_command("sub", to_sub, mode="full")
                self._active_keys = desired
            except Exception as exc:
                logger.warning("Failed to sync upstream subscriptions: %s", exc)
        else:
            self._active_keys = set()

    async def _send_ws_command(self, method: str, keys: List[str], mode: str = "full") -> None:
        if not self._ws or not keys:
            return
        # Chunk into batches of 100 to respect Upstox frame limits
        for i in range(0, len(keys), 100):
            chunk = keys[i : i + 100]
            msg = {
                "guid": str(uuid4()),
                "method": method,
                "data": {"mode": mode, "instrumentKeys": chunk},
            }
            await self._ws.send(json.dumps(msg).encode("utf-8"))

    async def _run_ws_loop(self) -> None:
        backoff = 1.0
        while self._running:
            token_check = rest.inspect_access_token()
            if not token_check["valid"]:
                self.set_auth_failed(str(token_check.get("reason") or "Token invalid/expired"))
                await asyncio.sleep(15.0)
                continue

            try:
                self.connection_state = "CONNECTING"
                self.status = "CONNECTING"
                ws_uri = await rest.authorize_market_data_feed_v3()
                self.authentication_status = "AUTHENTICATED"
                self.last_error = None

                async with websockets.connect(
                    ws_uri,
                    ping_interval=20,
                    ping_timeout=10,
                    max_size=4 * 1024 * 1024,
                ) as ws:
                    self._ws = ws
                    self.connection_state = "CONNECTED"
                    self.status = "LIVE"
                    self.protobuf_status = "ACTIVE"
                    self.reconnect_attempts = 0
                    backoff = 1.0

                    desired = sorted(self._all_desired_keys())
                    if desired:
                        await self._send_ws_command("sub", desired, mode="full")
                        self._active_keys = set(desired)

                    await self._broadcast_status()

                    async for message in ws:
                        if not self._running:
                            break
                        if isinstance(message, bytes):
                            self._handle_binary_frame(message)
                        elif isinstance(message, str):
                            logger.debug("Upstox WS text message: %s", message[:200])

            except asyncio.CancelledError:
                break
            except rest.UpstoxApiError as exc:
                if exc.status_code in (401, 403):
                    self.set_auth_failed(exc.message)
                    await self._broadcast_status()
                    await asyncio.sleep(30.0)
                    continue
                self.last_error = exc.message
            except Exception as exc:
                self.last_error = str(exc)
                logger.warning("Upstox WS disconnected (%s); reconnecting in %.1fs", exc, backoff)

            self._ws = None
            self._active_keys = set()
            if self._running:
                self.reconnect_attempts += 1
                self.connection_state = "RECONNECTING"
                self.status = "RECONNECTING"
                self.protobuf_status = "WAITING"
                await self._broadcast_status()
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2.0, 30.0)

    def _handle_binary_frame(self, payload: bytes) -> None:
        try:
            ticks = decode_feed(payload)
        except Exception as exc:
            self.protobuf_status = "DECODE_ERROR"
            logger.warning("Protobuf decode error: %s", exc)
            return

        if not ticks:
            return

        self.ws_messages_received += 1
        self.protobuf_status = "ACTIVE"
        now_utc = datetime.now(timezone.utc)
        now_ist = now_utc.astimezone(IST)
        self.last_feed_received_at = now_utc.isoformat()
        self.last_feed_received_ist = now_ist.strftime("%H:%M:%S IST")

        today_iso = now_ist.date().isoformat()
        if self._session_date_iso != today_iso:
            self._vol_buckets.clear()
            self._option_history.clear()
            self._session_date_iso = today_iso

        for key, tick in ticks.items():
            prev = self.latest_ticks.get(key)
            # Merge fields so partial LTPC ticks don't wipe out OI/volume/greeks from earlier fullFeed ticks
            if prev:
                merged = {**prev, **{k: v for k, v in tick.items() if v is not None}}
            else:
                merged = tick

            # Track volume interval boundaries using verified cumulative volume
            cum_vol = merged.get("volume")
            if isinstance(cum_vol, int) and cum_vol >= 0:
                event_ms = merged.get("last_trade_time") or merged.get("current_ts") or int(time.time() * 1000)
                event_s = int(event_ms / 1000)
                self._update_volume_buckets(key, event_s, cum_vol)
                merged["interval_volumes"] = self.get_interval_volumes(key)

            # Track option history for 1m/5m/15m/30m buildup comparisons
            if key in self._option_keys and merged.get("ltp") is not None:
                event_s = int((merged.get("current_ts") or time.time() * 1000) / 1000)
                hist = self._option_history.setdefault(key, deque(maxlen=400))
                if not hist or (event_s - hist[-1][0]) >= 15:
                    hist.append((event_s, float(merged["ltp"]), float(merged.get("oi") or 0.0)))

            self.latest_ticks[key] = merged
            self._dirty_keys.add(key)

            if merged.get("exchange_timestamp_ist"):
                self.last_exchange_ts_ist = merged["exchange_timestamp_ist"]
            if merged.get("server_timestamp_ist"):
                self.last_server_ts_ist = merged["server_timestamp_ist"]

    def _update_volume_buckets(self, key: str, event_s: int, cum_vol: int) -> None:
        key_buckets = self._vol_buckets.setdefault(key, {})
        for label, sec in INTERVAL_SECONDS.items():
            bucket_start = (event_s // sec) * sec
            existing = key_buckets.get(label)
            if existing is None:
                key_buckets[label] = (bucket_start, cum_vol, None)
            else:
                prev_start, start_vol, prev_interval_vol = existing
                if bucket_start > prev_start:
                    # Completed previous bucket
                    completed_vol = max(0, cum_vol - start_vol)
                    key_buckets[label] = (bucket_start, cum_vol, completed_vol)
                elif bucket_start == prev_start and cum_vol < start_vol:
                    # Session reset or out-of-order lower volume guard
                    key_buckets[label] = (bucket_start, cum_vol, prev_interval_vol)

    def get_interval_volumes(self, key: str) -> Dict[str, Optional[int]]:
        tick = self.latest_ticks.get(key)
        cum_vol = tick.get("volume") if tick else None
        key_buckets = self._vol_buckets.get(key, {})
        out: Dict[str, Optional[int]] = {}
        for label in INTERVAL_SECONDS:
            b = key_buckets.get(label)
            if b is None or cum_vol is None:
                out[label] = None
            else:
                _, start_vol, _ = b
                out[label] = max(0, int(cum_vol) - int(start_vol))
        return out

    def get_option_reference(self, key: str, lookback_seconds: int) -> Optional[Tuple[float, float]]:
        """Return (ltp, oi) from `lookback_seconds` ago for intraday buildup comparison."""
        hist = self._option_history.get(key)
        if not hist:
            return None
        target_ts = hist[-1][0] - lookback_seconds
        # Find closest sample at or before target_ts
        best = hist[0]
        for sample in hist:
            if sample[0] <= target_ts:
                best = sample
            else:
                break
        return (best[1], best[2])

    async def _run_broadcast_loop(self) -> None:
        """Batch dirty ticks every 300ms and push to connected frontend clients."""
        while self._running:
            await asyncio.sleep(0.30)
            if not self.clients or not self._dirty_keys:
                continue
            keys = list(self._dirty_keys)
            self._dirty_keys.clear()
            batch = {}
            for k in keys:
                t = self.latest_ticks.get(k)
                if t:
                    batch[k] = {
                        "ltp": t.get("ltp"),
                        "close_price": t.get("close_price"),
                        "oi": t.get("oi"),
                        "volume": t.get("volume"),
                        "iv": t.get("iv"),
                        "greeks": t.get("greeks"),
                        "interval_volumes": t.get("interval_volumes"),
                        "exchange_timestamp_ist": t.get("exchange_timestamp_ist"),
                        "server_timestamp_ist": t.get("server_timestamp_ist"),
                        "received_at_ist": t.get("received_at_ist"),
                        "received_at": t.get("received_at"),
                    }
            if not batch:
                continue
            payload = json.dumps({
                "type": "ticks",
                "ticks": batch,
                "status": self.get_status(),
            })
            dead = []
            for ws in list(self.clients):
                try:
                    await ws.send_text(payload)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                self.clients.discard(ws)

    async def _broadcast_status(self) -> None:
        if not self.clients:
            return
        payload = json.dumps({"type": "status", **self.get_status()})
        for ws in list(self.clients):
            try:
                await ws.send_text(payload)
            except Exception:
                self.clients.discard(ws)

    def get_status(self) -> Dict[str, Any]:
        sess = get_market_session_info()
        data_age = None
        if self.last_feed_received_at:
            try:
                dt = datetime.fromisoformat(self.last_feed_received_at.replace("Z", "+00:00"))
                data_age = round(max(0.0, (datetime.now(timezone.utc) - dt).total_seconds()), 1)
            except Exception:
                pass
        return {
            "status": self.status,
            "connection_state": self.connection_state,
            "authentication_status": self.authentication_status,
            "protobuf_status": self.protobuf_status,
            "active_subscriptions": len(self._active_keys),
            "desired_subscriptions": len(self._all_desired_keys()),
            "live_instrument_count": len(self.latest_ticks),
            "ws_messages_received": self.ws_messages_received,
            "reconnect_attempts": self.reconnect_attempts,
            "last_feed_received_at": self.last_feed_received_at,
            "last_feed_received_ist": self.last_feed_received_ist,
            "last_exchange_ts_ist": self.last_exchange_ts_ist,
            "last_server_ts_ist": self.last_server_ts_ist,
            "data_age_seconds": data_age,
            "last_error": self.last_error,
            "market_session": sess,
        }


market_store = SharedMarketStore()
