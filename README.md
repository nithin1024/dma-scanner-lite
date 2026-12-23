# DMA Scanner Lite

Ultra-fast, lightweight, real-time NIFTY 50 option-chain & heavyweight volume analysis terminal built with FastAPI, Upstox V3 WebSocket + Protobuf, and React + Vite + Tailwind.

## Architecture

```
Upstox Market Data Feed V3 (Protobuf)
  -> Backend Protobuf Decoder (decode_feed)
  -> Shared In-Memory Market Store (SharedMarketStore, deduplicated keys)
  -> Batched Frontend WebSocket (/ws/live-feed, ~300ms)
  -> React Trading Terminal (6-section single dashboard)
```

## Quick Start (Local)

1. Configure `backend/.env` using `.env.example` (never commit tokens).
2. Install frontend dependencies & build:
   ```powershell
   cd frontend
   npm install
   npm run build
   ```
3. Start backend (port `8001`):
   ```powershell
   cd backend
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
   ```
4. Start frontend dev server (port `5174`) or serve built `frontend/dist` directly from FastAPI at `http://127.0.0.1:8001/`.

## Avoiding Cold Starts

Free-tier hosting services sleep after inactivity, causing 30–60s cold starts and dropping the live Upstox WebSocket stream. Deploy the backend on an **always-on** plan (e.g. Render `starter` or a small VPS/container) so the single shared WebSocket remains warm and snapshots continue recording at 1m/5m intervals.
