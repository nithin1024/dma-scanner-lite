import type { AnalysisInterval, OptionChainPayload, SnapshotItem, StocksDashboardPayload } from '../types';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

async function fetchJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(url, { signal });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail || body.message || detail;
    } catch {
      // ignore
    }
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  return res.json();
}

export function fetchOptionChain(params: {
  symbol: string;
  strikeRange: number;
  expiry?: string;
  analysisInterval: AnalysisInterval;
  snapshotTime?: string;
  signal?: AbortSignal;
}): Promise<OptionChainPayload> {
  const q = new URLSearchParams({
    symbol: params.symbol,
    strike_range: String(params.strikeRange),
    analysis_interval: params.analysisInterval,
  });
  if (params.expiry) q.set('expiry', params.expiry);
  if (params.snapshotTime) q.set('snapshot_time', params.snapshotTime);
  return fetchJson<OptionChainPayload>(`${API_BASE}/options/chain?${q.toString()}`, params.signal);
}

export function fetchSnapshots(symbol: string, signal?: AbortSignal): Promise<{ snapshots: SnapshotItem[] }> {
  return fetchJson(`${API_BASE}/options/snapshots?symbol=${encodeURIComponent(symbol)}`, signal);
}

export function fetchStocksDashboard(signal?: AbortSignal): Promise<StocksDashboardPayload> {
  return fetchJson(`${API_BASE}/stocks/dashboard`, signal);
}

export function fetchStrategyPayoff(symbol: string, expiry: string, strategy: string, signal?: AbortSignal) {
  const q = new URLSearchParams({ symbol, expiry, strategy });
  return fetchJson<any>(`${API_BASE}/options/strategy-payoff?${q.toString()}`, signal);
}

export function fetchChartCandles(instrumentKey: string, interval = '5', signal?: AbortSignal) {
  const q = new URLSearchParams({ instrument_key: instrumentKey, interval });
  return fetchJson<{ instrument_key: string; interval: string; candles: any[]; count: number }>(
    `${API_BASE}/chart/candles?${q.toString()}`,
    signal,
  );
}

export function formatIndianNumber(val: number | null | undefined, useLakhCrore = true): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A';
  const abs = Math.abs(val);
  const sign = val < 0 ? '-' : '';
  if (useLakhCrore) {
    if (abs >= 1e7) return `${sign}${(abs / 1e7).toFixed(2)} Cr`;
    if (abs >= 1e5) return `${sign}${(abs / 1e5).toFixed(2)} L`;
    if (abs >= 1e3) return `${sign}${(abs / 1e3).toFixed(1)} K`;
  }
  return val.toLocaleString('en-IN');
}

export function formatPrice(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A';
  return `₹${val.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}
