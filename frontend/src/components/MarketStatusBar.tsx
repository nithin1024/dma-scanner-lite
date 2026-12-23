import React from 'react';
import { Activity, Clock, Database, RefreshCw, Wifi, WifiOff } from 'lucide-react';
import type { AnalysisInterval, FeedStatus, MarketSessionInfo, SnapshotItem } from '../types';

interface Props {
  symbol: string;
  onSymbolChange: (s: string) => void;
  expiry: string;
  expiries: string[];
  onExpiryChange: (e: string) => void;
  strikeRange: number;
  onStrikeRangeChange: (r: number) => void;
  analysisInterval: AnalysisInterval;
  onAnalysisIntervalChange: (iv: AnalysisInterval) => void;
  mode: 'LIVE' | 'SNAPSHOT';
  onModeChange: (m: 'LIVE' | 'SNAPSHOT') => void;
  snapshots: SnapshotItem[];
  selectedSnapshot: string;
  onSnapshotChange: (s: string) => void;
  useLakhCrore: boolean;
  onToggleLakhCrore: () => void;
  onRefresh: () => void;
  loading: boolean;
  feedStatus: FeedStatus | null;
  sessionInfo: MarketSessionInfo | null;
  uiUpdatedIst: string;
  lastSuccessIst: string;
}

export const MarketStatusBar: React.FC<Props> = ({
  symbol,
  onSymbolChange,
  expiry,
  expiries,
  onExpiryChange,
  strikeRange,
  onStrikeRangeChange,
  analysisInterval,
  onAnalysisIntervalChange,
  mode,
  onModeChange,
  snapshots,
  selectedSnapshot,
  onSnapshotChange,
  useLakhCrore,
  onToggleLakhCrore,
  onRefresh,
  loading,
  feedStatus,
  sessionInfo,
  uiUpdatedIst,
  lastSuccessIst,
}) => {
  const wsConnected = feedStatus?.connection_state === 'CONNECTED';
  const isOpen = sessionInfo?.is_market_open ?? false;
  const delaySec = feedStatus?.data_age_seconds;

  return (
    <header className="rounded-xl bg-[#0D1322] border border-[#1E293B] p-3 space-y-2.5">
      {/* Top Row: Brand + Controls */}
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex items-center gap-2.5">
          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-cyan-500/10 border border-cyan-500/30">
            <Activity className="w-4 h-4 text-cyan-400" />
            <span className="font-bold text-sm tracking-tight text-white">DMA Scanner <span className="text-cyan-400">Lite</span></span>
          </div>

          {mode === 'SNAPSHOT' && (
            <span className="px-2.5 py-1 rounded-md bg-amber-500/20 border border-amber-500/50 text-amber-300 text-xs font-bold tracking-wide">
              HISTORICAL MODE
            </span>
          )}

          <span
            className={`px-2 py-0.5 rounded text-[11px] font-semibold border ${
              isOpen
                ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                : 'bg-slate-800 text-slate-300 border-slate-700'
            }`}
          >
            {sessionInfo?.display_label || 'Checking Market Session...'}
          </span>
        </div>

        {/* Selectors */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            value={symbol}
            onChange={(e) => onSymbolChange(e.target.value)}
            className="bg-[#070B14] border border-[#26324A] rounded-lg px-2.5 py-1.5 text-cyan-300 font-semibold focus:outline-none focus:border-cyan-500"
            aria-label="Underlying"
          >
            <option value="NIFTY">NIFTY 50</option>
            <option value="BANKNIFTY">BANKNIFTY</option>
          </select>

          <select
            value={expiry}
            onChange={(e) => onExpiryChange(e.target.value)}
            className="bg-[#070B14] border border-[#26324A] rounded-lg px-2.5 py-1.5 text-slate-200 font-mono focus:outline-none focus:border-cyan-500"
            aria-label="Expiry Date"
          >
            {expiries.length === 0 ? (
              <option value="">Expiry...</option>
            ) : (
              expiries.map((ex) => (
                <option key={ex} value={ex}>{ex}</option>
              ))
            )}
          </select>

          <select
            value={strikeRange}
            onChange={(e) => onStrikeRangeChange(Number(e.target.value))}
            className="bg-[#070B14] border border-[#26324A] rounded-lg px-2.5 py-1.5 text-slate-200 font-mono focus:outline-none focus:border-cyan-500"
            aria-label="Strike Range"
          >
            <option value={5}>ATM ±5</option>
            <option value={10}>ATM ±10</option>
            <option value={15}>ATM ±15</option>
            <option value={0}>All Strikes</option>
          </select>

          <select
            value={analysisInterval}
            onChange={(e) => onAnalysisIntervalChange(e.target.value as AnalysisInterval)}
            className="bg-[#070B14] border border-[#26324A] rounded-lg px-2.5 py-1.5 text-slate-200 font-mono focus:outline-none focus:border-cyan-500"
            aria-label="Analysis Interval"
          >
            <option value="1m">1m Buildup</option>
            <option value="5m">5m Buildup (Default)</option>
            <option value="15m">15m Buildup</option>
            <option value="30m">30m Buildup</option>
            <option value="prev_close">Prev Session Close</option>
          </select>

          <div className="flex rounded-lg border border-[#26324A] bg-[#070B14] p-0.5">
            <button
              type="button"
              onClick={() => onModeChange('LIVE')}
              className={`px-2.5 py-1 rounded-md font-semibold transition-colors ${
                mode === 'LIVE' ? 'bg-emerald-600 text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              Live
            </button>
            <button
              type="button"
              onClick={() => onModeChange('SNAPSHOT')}
              className={`px-2.5 py-1 rounded-md font-semibold transition-colors flex items-center gap-1 ${
                mode === 'SNAPSHOT' ? 'bg-amber-600 text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              <Database className="w-3 h-3" />
              Past Snapshots
            </button>
          </div>

          {mode === 'SNAPSHOT' && (
            <select
              value={selectedSnapshot}
              onChange={(e) => onSnapshotChange(e.target.value)}
              className="bg-[#070B14] border border-amber-500/40 rounded-lg px-2.5 py-1.5 text-amber-200 font-mono max-w-[220px]"
            >
              {snapshots.length === 0 ? (
                <option value="">No snapshots saved yet</option>
              ) : (
                snapshots.map((s) => (
                  <option key={s.captured_at} value={s.captured_at}>
                    {s.display_time} ({s.spot_price})
                  </option>
                ))
              )}
            </select>
          )}

          <button
            type="button"
            onClick={onToggleLakhCrore}
            className="px-2.5 py-1.5 rounded-lg border border-[#26324A] bg-[#070B14] text-slate-300 hover:text-white font-mono"
            title="Toggle Indian Lakh/Crore formatting"
          >
            {useLakhCrore ? 'L / Cr' : 'Raw'}
          </button>

          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-cyan-600/20 hover:bg-cyan-600/30 border border-cyan-500/40 text-cyan-300 font-semibold disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Bottom Row: Telemetry & Timestamps */}
      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#1E293B] text-[11px] font-mono text-slate-400">
        <div className="flex flex-wrap items-center gap-3">
          <span className={`flex items-center gap-1 font-semibold ${wsConnected ? 'text-emerald-400' : 'text-amber-400'}`}>
            {wsConnected ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
            WS: {feedStatus?.connection_state || 'DISCONNECTED'}
          </span>
          <span>
            Protobuf: <strong className="text-slate-200">{feedStatus?.protobuf_status || 'IDLE'}</strong>
          </span>
          <span>
            Subs: <strong className="text-cyan-300">{feedStatus?.active_subscriptions ?? 0}</strong>
          </span>
          <span>
            Delay:{' '}
            <strong className={delaySec != null && delaySec > 10 ? 'text-amber-400' : 'text-emerald-400'}>
              {delaySec != null ? `${delaySec}s` : 'N/A'}
            </strong>
          </span>
          {feedStatus?.last_error && (
            <span className="text-rose-400 font-semibold">Error: {feedStatus.last_error}</span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <span className="flex items-center gap-1">
            <Clock className="w-3 h-3 text-slate-500" />
            Exch: <strong className="text-slate-200">{feedStatus?.last_exchange_ts_ist || 'N/A'}</strong>
          </span>
          <span>
            Server: <strong className="text-slate-200">{feedStatus?.last_server_ts_ist || 'N/A'}</strong>
          </span>
          <span>
            UI: <strong className="text-slate-200">{uiUpdatedIst || 'N/A'}</strong>
          </span>
          <span>
            Last Verified: <strong className="text-cyan-300">{lastSuccessIst || 'N/A'}</strong>
          </span>
        </div>
      </div>
    </header>
  );
};
