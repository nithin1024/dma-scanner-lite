import React, { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react';
import { MarketStatusBar } from './components/MarketStatusBar';
import { SummaryCards } from './components/SummaryCards';
import { SupportResistanceCards } from './components/SupportResistanceCards';
import { OptionChainTable } from './components/OptionChainTable';
import { StockVolumeTable } from './components/StockVolumeTable';
import { fetchOptionChain, fetchSnapshots, fetchStocksDashboard } from './services/api';
import { wsManager } from './services/wsManager';
import type {
  AnalysisInterval,
  FeedStatus,
  LiveTick,
  OptionChainPayload,
  OptionsTab,
  RvolMode,
  SnapshotItem,
  StocksDashboardPayload,
  VolumeTimeframe,
} from './types';

const SecondaryOptionTabs = lazy(() =>
  import('./components/tabs/SecondaryOptionTabs').then((m) => ({ default: m.SecondaryOptionTabs })),
);
const OnDemandChartModal = lazy(() =>
  import('./components/OnDemandChartModal').then((m) => ({ default: m.OnDemandChartModal })),
);

const TABS: { id: OptionsTab; label: string }[] = [
  { id: 'CHAIN', label: '1. Live Option Chain' },
  { id: 'OI_PCR', label: '2. OI & PCR Analysis' },
  { id: 'MAX_PAIN', label: '3. Max Pain Engine' },
  { id: 'SUPPORT_RESISTANCE', label: '4. Support & Resistance' },
  { id: 'GREEKS_VOLATILITY', label: '5. Greeks & Volatility' },
  { id: 'STRATEGY_SIMULATOR', label: '6. Strategy Simulator' },
  { id: 'REGIME_VWAP', label: '7. Regime & VWAP' },
  { id: 'MONITOR_ALERTS', label: '8. Monitor & Alerts' },
];

function nowIstString(): string {
  return new Date().toLocaleTimeString('en-IN', {
    timeZone: 'Asia/Kolkata',
    hour12: false,
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }) + ' IST';
}

export function App() {
  const [symbol, setSymbol] = useState('NIFTY');
  const [expiry, setExpiry] = useState('');
  const [strikeRange, setStrikeRange] = useState(5);
  const [analysisInterval, setAnalysisInterval] = useState<AnalysisInterval>('5m');
  const [mode, setMode] = useState<'LIVE' | 'SNAPSHOT'>('LIVE');
  const [snapshots, setSnapshots] = useState<SnapshotItem[]>([]);
  const [selectedSnapshot, setSelectedSnapshot] = useState('');
  const [activeTab, setActiveTab] = useState<OptionsTab>('CHAIN');
  const [useLakhCrore, setUseLakhCrore] = useState(true);

  const [volumeTf, setVolumeTf] = useState<VolumeTimeframe>('full');
  const [rvolMode, setRvolMode] = useState<RvolMode>('time_adjusted');

  const [chain, setChain] = useState<OptionChainPayload | null>(null);
  const [stocks, setStocks] = useState<StocksDashboardPayload | null>(null);
  const [feedStatus, setFeedStatus] = useState<FeedStatus | null>(null);
  const [liveSpot, setLiveSpot] = useState<number | null>(null);

  const [chainLoading, setChainLoading] = useState(true);
  const [chainError, setChainError] = useState<string | null>(null);
  const [uiUpdatedIst, setUiUpdatedIst] = useState(nowIstString());
  const [lastSuccessIst, setLastSuccessIst] = useState('');

  const [chartTarget, setChartTarget] = useState<{ instrumentKey: string; label: string } | null>(null);

  const chainAbortRef = useRef<AbortController | null>(null);
  const stocksAbortRef = useRef<AbortController | null>(null);

  const loadOptionChain = useCallback(
    async (opts?: { snapTime?: string }) => {
      chainAbortRef.current?.abort();
      const ctrl = new AbortController();
      chainAbortRef.current = ctrl;
      setChainLoading(true);
      setChainError(null);

      try {
        const data = await fetchOptionChain({
          symbol,
          strikeRange,
          expiry: expiry || undefined,
          analysisInterval,
          snapshotTime: opts?.snapTime,
          signal: ctrl.signal,
        });
        setChain(data);
        if (!expiry && data.expiry) setExpiry(data.expiry);
        if (data.feed_status) setFeedStatus(data.feed_status);
        setLiveSpot(null);
        const ts = nowIstString();
        setUiUpdatedIst(ts);
        setLastSuccessIst(ts);
      } catch (err: any) {
        if (err.name !== 'AbortError') {
          setChainError(err.message || 'Option chain unavailable');
        }
      } finally {
        setChainLoading(false);
      }
    },
    [symbol, expiry, strikeRange, analysisInterval],
  );

  const loadStocks = useCallback(async () => {
    stocksAbortRef.current?.abort();
    const ctrl = new AbortController();
    stocksAbortRef.current = ctrl;
    try {
      const data = await fetchStocksDashboard(ctrl.signal);
      setStocks(data);
    } catch {
      // keep last verified stocks if transient error
    }
  }, []);

  // Load chain + stocks in parallel on mount or parameter change
  useEffect(() => {
    if (mode === 'LIVE') {
      loadOptionChain();
    }
  }, [mode, loadOptionChain]);

  useEffect(() => {
    loadStocks();
  }, [loadStocks]);

  // Load snapshots list only when user switches to Past Snapshots mode
  useEffect(() => {
    if (mode !== 'SNAPSHOT') return;
    const ctrl = new AbortController();
    fetchSnapshots(symbol, ctrl.signal)
      .then((res) => {
        const list = res.snapshots || [];
        setSnapshots(list);
        if (list.length > 0) {
          const first = list[0].captured_at;
          setSelectedSnapshot(first);
          loadOptionChain({ snapTime: first });
        }
      })
      .catch(() => {});
    return () => ctrl.abort();
  }, [mode, symbol]);

  // Periodic full-chain REST refresh every 45s ONLY during LIVE market hours
  useEffect(() => {
    if (mode !== 'LIVE' || !chain?.session_info?.is_market_open) return;
    const id = window.setInterval(() => {
      loadOptionChain();
    }, 45000);
    return () => window.clearInterval(id);
  }, [mode, chain?.session_info?.is_market_open, loadOptionChain]);

  // Single shared WebSocket subscription for incremental cell updates
  useEffect(() => {
    if (mode === 'SNAPSHOT') return;

    const unsub = wsManager.subscribe(
      (ticks: Record<string, LiveTick>, status?: FeedStatus) => {
        if (status) setFeedStatus(status);
        setUiUpdatedIst(nowIstString());

        // 1. Update Spot
        setChain((prev) => {
          if (!prev) return prev;
          const spotTick = ticks[prev.instrument_key];
          if (spotTick?.ltp != null) {
            setLiveSpot(spotTick.ltp);
          }

          let changed = false;
          const nextRows = prev.rows.map((row) => {
            const ceTick = row.ce.instrument_key ? ticks[row.ce.instrument_key] : undefined;
            const peTick = row.pe.instrument_key ? ticks[row.pe.instrument_key] : undefined;
            if (!ceTick && !peTick) return row;
            changed = true;
            return {
              ...row,
              ce: ceTick
                ? {
                    ...row.ce,
                    ltp: ceTick.ltp ?? row.ce.ltp,
                    oi: ceTick.oi ?? row.ce.oi,
                    volume: ceTick.volume ?? row.ce.volume,
                    iv: ceTick.iv ?? row.ce.iv,
                    delta: ceTick.greeks?.delta ?? row.ce.delta,
                  }
                : row.ce,
              pe: peTick
                ? {
                    ...row.pe,
                    ltp: peTick.ltp ?? row.pe.ltp,
                    oi: peTick.oi ?? row.pe.oi,
                    volume: peTick.volume ?? row.pe.volume,
                    iv: peTick.iv ?? row.pe.iv,
                    delta: peTick.greeks?.delta ?? row.pe.delta,
                  }
                : row.pe,
            };
          });
          return changed ? { ...prev, rows: nextRows } : prev;
        });

        // 2. Update Stocks (Top 7 & Banking simultaneously from the same ticks)
        setStocks((prev) => {
          if (!prev) return prev;
          const patchList = (list: typeof prev.top7.stocks) => {
            let anyChanged = false;
            const updated = list.map((st) => {
              const t = ticks[st.instrument_key];
              if (!t) return st;
              anyChanged = true;
              const ltp = t.ltp ?? st.ltp;
              const prevClose = st.previous_close;
              const chgPct =
                ltp != null && prevClose && prevClose > 0
                  ? Number((((ltp - prevClose) / prevClose) * 100).toFixed(2))
                  : st.price_change_pct;
              const idxContrib =
                prev.previous_nifty_close && chgPct != null
                  ? Number((prev.previous_nifty_close * (st.weight_pct / 100) * (chgPct / 100)).toFixed(2))
                  : st.index_point_contribution;
              return {
                ...st,
                ltp: ltp != null ? Number(ltp.toFixed(2)) : st.ltp,
                price_change_pct: chgPct,
                session_volume: t.volume ?? st.session_volume,
                interval_volumes: t.interval_volumes ?? st.interval_volumes,
                index_point_contribution: idxContrib,
                last_updated_ist: t.received_at_ist ?? st.last_updated_ist,
              };
            });
            return { anyChanged, updated };
          };

          const t7 = patchList(prev.top7.stocks);
          const bk = patchList(prev.banking.stocks);
          if (!t7.anyChanged && !bk.anyChanged) return prev;

          const sumContrib = (arr: typeof t7.updated) => {
            const vals = arr.map((x) => x.index_point_contribution).filter((v): v is number => v != null);
            return vals.length ? Number(vals.reduce((a, b) => a + b, 0).toFixed(2)) : null;
          };

          return {
            ...prev,
            top7: { ...prev.top7, stocks: t7.updated, combined_index_point_contribution: sumContrib(t7.updated) },
            banking: { ...prev.banking, stocks: bk.updated, combined_index_point_contribution: sumContrib(bk.updated) },
          };
        });
      },
      (status) => setFeedStatus(status),
    );

    return unsub;
  }, [mode]);

  return (
    <div className="min-h-screen bg-[#070B14] text-slate-100 px-3 py-3 space-y-3 max-w-[1680px] mx-auto">
      {/* 1. Live Market Status and Underlying Selection */}
      <MarketStatusBar
        symbol={symbol}
        onSymbolChange={(s) => {
          setSymbol(s);
          setExpiry('');
        }}
        expiry={expiry}
        expiries={chain?.available_expiries || []}
        onExpiryChange={setExpiry}
        strikeRange={strikeRange}
        onStrikeRangeChange={setStrikeRange}
        analysisInterval={analysisInterval}
        onAnalysisIntervalChange={setAnalysisInterval}
        mode={mode}
        onModeChange={setMode}
        snapshots={snapshots}
        selectedSnapshot={selectedSnapshot}
        onSnapshotChange={(snap) => {
          setSelectedSnapshot(snap);
          if (snap) loadOptionChain({ snapTime: snap });
        }}
        useLakhCrore={useLakhCrore}
        onToggleLakhCrore={() => setUseLakhCrore((v) => !v)}
        onRefresh={() => {
          if (mode === 'SNAPSHOT' && selectedSnapshot) loadOptionChain({ snapTime: selectedSnapshot });
          else {
            loadOptionChain();
            loadStocks();
          }
        }}
        loading={chainLoading}
        feedStatus={feedStatus}
        sessionInfo={chain?.session_info || stocks?.session_info || null}
        uiUpdatedIst={uiUpdatedIst}
        lastSuccessIst={lastSuccessIst}
      />

      {/* 2. NIFTY Market Summary Cards */}
      <SummaryCards chain={chain} liveSpot={liveSpot} />

      {/* 3. Dynamic S1, S2, R1, R2 & ATM Levels */}
      <SupportResistanceCards chain={chain} useLakhCrore={useLakhCrore} />

      {/* 4. Live 20-Column Option Chain & 8 Analysis Tabs */}
      <section className="rounded-xl bg-[#0D1322] border border-[#1E293B] p-3 space-y-3">
        <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap transition-colors ${
                activeTab === t.id
                  ? 'bg-cyan-500 text-slate-950 font-bold'
                  : 'bg-[#070B14] text-slate-400 hover:text-white border border-[#1E293B]'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {chainError && (
          <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/40 text-xs text-rose-300 font-mono">
            {chainError}
          </div>
        )}

        {!chain && chainLoading ? (
          <div className="py-12 text-center text-xs text-cyan-300 font-mono">
            Loading live {symbol} option chain...
          </div>
        ) : chain ? (
          activeTab === 'CHAIN' ? (
            <OptionChainTable
              chain={chain}
              useLakhCrore={useLakhCrore}
              onSelectChart={(instrumentKey, label) => setChartTarget({ instrumentKey, label })}
            />
          ) : (
            <Suspense fallback={<div className="py-8 text-center text-xs text-cyan-300 font-mono">Loading tab module...</div>}>
              <SecondaryOptionTabs activeTab={activeTab} chain={chain} useLakhCrore={useLakhCrore} />
            </Suspense>
          )
        ) : null}
      </section>

      {/* 5. Top 7 NIFTY 50 Heavyweights & Live Volume Analytics */}
      <StockVolumeTable
        title="Top 7 NIFTY 50 Heavyweights & Live Volume Analytics"
        subtitle="Real-time deduplicated Upstox feed with 6-session historical baseline, Time-Adjusted RVOL, and actual NIFTY index point contribution."
        accentColor="amber"
        group={stocks?.top7 || null}
        weightSourceDate={stocks?.weight_source_date || 'N/A'}
        volumeTf={volumeTf}
        onVolumeTfChange={setVolumeTf}
        rvolMode={rvolMode}
        onRvolModeChange={setRvolMode}
        useLakhCrore={useLakhCrore}
        onSelectStock={(instrumentKey, label) => setChartTarget({ instrumentKey, label })}
      />

      {/* 6. Banking Sector Leaders & Live Volume Analytics */}
      <StockVolumeTable
        title="Banking Sector Leaders & Live Volume Analytics"
        subtitle="Uses the exact same centralized market-data store as Heavyweights — zero duplicate API or WebSocket subscriptions."
        accentColor="cyan"
        group={stocks?.banking || null}
        weightSourceDate={stocks?.weight_source_date || 'N/A'}
        volumeTf={volumeTf}
        onVolumeTfChange={setVolumeTf}
        rvolMode={rvolMode}
        onRvolModeChange={setRvolMode}
        useLakhCrore={useLakhCrore}
        onSelectStock={(instrumentKey, label) => setChartTarget({ instrumentKey, label })}
      />

      {/* Lazy-Loaded On-Demand Chart Modal */}
      {chartTarget && (
        <Suspense fallback={null}>
          <OnDemandChartModal
            instrumentKey={chartTarget.instrumentKey}
            label={chartTarget.label}
            onClose={() => setChartTarget(null)}
          />
        </Suspense>
      )}
    </div>
  );
}

export default App;
