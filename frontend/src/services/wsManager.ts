import type { FeedStatus, LiveTick } from '../types';

type TickHandler = (ticks: Record<string, LiveTick>, status?: FeedStatus) => void;
type StatusHandler = (status: FeedStatus) => void;

class LiteWebSocketManager {
  private ws: WebSocket | null = null;
  private tickHandlers = new Set<TickHandler>();
  private statusHandlers = new Set<StatusHandler>();
  private reconnectAttempt = 0;
  private reconnectTimer: number | null = null;
  private pingTimer: number | null = null;

  private getWsUrl(): string {
    const custom = import.meta.env.VITE_WS_URL;
    if (custom) return custom;
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${proto}//${window.location.host}/ws/live-feed`;
  }

  public connect(): void {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }
    try {
      const ws = new WebSocket(this.getWsUrl());
      this.ws = ws;

      ws.onopen = () => {
        this.reconnectAttempt = 0;
        if (this.pingTimer) window.clearInterval(this.pingTimer);
        this.pingTimer = window.setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) ws.send('ping');
        }, 20000);
      };

      ws.onmessage = (ev) => {
        if (ev.data === 'pong') return;
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === 'ticks' && msg.ticks) {
            this.tickHandlers.forEach((cb) => cb(msg.ticks, msg.status));
            if (msg.status) this.statusHandlers.forEach((cb) => cb(msg.status));
          } else if (msg.type === 'status') {
            this.statusHandlers.forEach((cb) => cb(msg));
          }
        } catch {
          // ignore malformed frames
        }
      };

      ws.onclose = () => {
        this.cleanupTimers();
        this.scheduleReconnect();
      };

      ws.onerror = () => {
        ws.close();
      };
    } catch {
      this.scheduleReconnect();
    }
  }

  private cleanupTimers(): void {
    if (this.pingTimer) {
      window.clearInterval(this.pingTimer);
      this.pingTimer = null;
    }
  }

  private scheduleReconnect(): void {
    if (this.reconnectTimer) window.clearTimeout(this.reconnectTimer);
    const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempt), 15000);
    this.reconnectAttempt += 1;
    this.reconnectTimer = window.setTimeout(() => this.connect(), delay);
  }

  public subscribe(onTicks: TickHandler, onStatus?: StatusHandler): () => void {
    this.tickHandlers.add(onTicks);
    if (onStatus) this.statusHandlers.add(onStatus);
    this.connect();
    return () => {
      this.tickHandlers.delete(onTicks);
      if (onStatus) this.statusHandlers.delete(onStatus);
    };
  }
}

export const wsManager = new LiteWebSocketManager();
