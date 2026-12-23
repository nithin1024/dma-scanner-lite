import React, { useEffect, useState } from 'react';
import type { OptionChainPayload, OptionsTab } from '../../types';
import { fetchStrategyPayoff, formatIndianNumber } from '../../services/api';

interface Props {
  activeTab: OptionsTab;
  chain: OptionChainPayload;
  useLakhCrore: boolean;
}

export const SecondaryOptionTabs: React.FC<Props> = ({ activeTab, chain, useLakhCrore }) => {
  const [strategy, setStrategy] = useState('Long Straddle');
  const [payoff, setPayoff] = useState<any>(null);
  const [payoffLoading, setPayoffLoading] = useState(false);

  useEffect(() => {
    if (activeTab !== 'STRATEGY_SIMULATOR') return;
    const ctrl = new AbortController();
    setPayoffLoading(true);
    fetchStrategyPayoff(chain.symbol, chain.expiry, strategy, ctrl.signal)
      .then(setPayoff)
      .catch(() => {})
      .finally(() => setPayoffLoading(false));
    return () => ctrl.abort();
  }, [activeTab, chain.symbol, chain.expiry, strategy]);

  if (activeTab === 'OI_PCR') {
    return (
      <div className="rounded-xl bg-[#0B101D] border border-[#1E293B] p-4 space-y-3">
        <h3 className="text-sm font-bold text-white">Full-Chain OI &amp; PCR Analysis ({chain.expiry})</h3>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
          <div className="p-3 rounded-lg bg-[#070B14] border border-[#1E293B]">
            <div className="text-slate-400">Total Call OI</div>
            <div className="text-base font-bold text-rose-400">{formatIndianNumber(chain.totals.total_call_oi, useLakhCrore)}</div>
          </div>
          <div className="p-3 rounded-lg bg-[#070B14] border border-[#1E293B]">
            <div className="text-slate-400">Total Put OI</div>
            <div className="text-base font-bold text-emerald-400">{formatIndianNumber(chain.totals.total_put_oi, useLakhCrore)}</div>
          </div>
          <div className="p-3 rounded-lg bg-[#070B14] border border-[#1E293B]">
            <div className="text-slate-400">OI PCR (Put / Call)</div>
            <div className="text-base font-bold text-cyan-300">{chain.totals.oi_pcr?.toFixed(2) ?? 'N/A'}</div>
          </div>
          <div className="p-3 rounded-lg bg-[#070B14] border border-[#1E293B]">
            <div className="text-slate-400">Volume PCR</div>
            <div className="text-base font-bold text-cyan-300">{chain.totals.vol_pcr?.toFixed(2) ?? 'N/A'}</div>
          </div>
        </div>
      </div>
    );
  }

  if (activeTab === 'MAX_PAIN') {
    const table = chain.max_pain?.payout_table || [];
    return (
      <div className="rounded-xl bg-[#0B101D] border border-[#1E293B] p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-white">Max Pain Engine (Full Expiry Chain)</h3>
          <span className="text-sm font-mono font-bold text-amber-300">
            Max Pain: {chain.max_pain?.max_pain_strike ?? 'N/A'}
          </span>
        </div>
        <div className="overflow-x-auto max-h-80 border border-[#1E293B] rounded-lg">
          <table className="w-full text-xs font-mono">
            <thead className="bg-[#0F172A] text-slate-400 sticky top-0">
              <tr>
                <th className="py-2 px-3 text-left">Expiry Price</th>
                <th className="py-2 px-3 text-right">Call Payout</th>
                <th className="py-2 px-3 text-right">Put Payout</th>
                <th className="py-2 px-3 text-right">Total Payout</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1E293B]/60">
              {table.slice(0, 40).map((r) => (
                <tr
                  key={r.hypothetical_expiry_price}
                  className={r.hypothetical_expiry_price === chain.max_pain?.max_pain_strike ? 'bg-amber-500/20 text-amber-200 font-bold' : ''}
                >
                  <td className="py-1.5 px-3">{r.hypothetical_expiry_price}</td>
                  <td className="py-1.5 px-3 text-right">{formatIndianNumber(r.ce_payout, useLakhCrore)}</td>
                  <td className="py-1.5 px-3 text-right">{formatIndianNumber(r.pe_payout, useLakhCrore)}</td>
                  <td className="py-1.5 px-3 text-right">{formatIndianNumber(r.total_payout, useLakhCrore)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  if (activeTab === 'SUPPORT_RESISTANCE') {
    const sr = chain.support_resistance;
    const rows = [
      { label: 'R2 (Secondary Resistance)', data: sr?.r2 },
      { label: 'R1 (Primary Resistance)', data: sr?.r1 },
      { label: 'S1 (Primary Support)', data: sr?.s1 },
      { label: 'S2 (Secondary Support)', data: sr?.s2 },
    ];
    return (
      <div className="rounded-xl bg-[#0B101D] border border-[#1E293B] p-4 space-y-2">
        <h3 className="text-sm font-bold text-white">Dynamic Support &amp; Resistance Breakdown</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs font-mono">
            <thead className="bg-[#0F172A] text-slate-400">
              <tr>
                <th className="py-2 px-3 text-left">Level</th>
                <th className="py-2 px-3 text-right">Strike</th>
                <th className="py-2 px-3 text-right">Total OI</th>
                <th className="py-2 px-3 text-right">OI Change</th>
                <th className="py-2 px-3 text-left">Buildup</th>
                <th className="py-2 px-3 text-right">Strength</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1E293B]/60">
              {rows.map((r) => (
                <tr key={r.label}>
                  <td className="py-2 px-3 font-sans text-slate-200">{r.label}</td>
                  <td className="py-2 px-3 text-right font-bold text-white">{r.data?.strike ?? 'N/A'}</td>
                  <td className="py-2 px-3 text-right">{formatIndianNumber(r.data?.total_oi, useLakhCrore)}</td>
                  <td className="py-2 px-3 text-right">{formatIndianNumber(r.data?.oi_change, useLakhCrore)}</td>
                  <td className="py-2 px-3 text-cyan-300">{r.data?.buildup ?? 'N/A'}</td>
                  <td className="py-2 px-3 text-right">{r.data?.strength_score != null ? `${r.data.strength_score}%` : 'N/A'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  if (activeTab === 'GREEKS_VOLATILITY') {
    return (
      <div className="rounded-xl bg-[#0B101D] border border-[#1E293B] p-4 space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-white">Greeks &amp; Implied Volatility</h3>
          <span className="text-xs font-mono text-cyan-300">ATM IV: {chain.exposures?.atm_iv_pct ?? 'N/A'}%</span>
        </div>
        <div className="overflow-x-auto max-h-80">
          <table className="w-full text-xs font-mono">
            <thead className="bg-[#0F172A] text-slate-400 sticky top-0">
              <tr>
                <th className="py-2 px-2 text-right">CE Delta</th>
                <th className="py-2 px-2 text-right">CE Theta</th>
                <th className="py-2 px-2 text-right">CE Vega</th>
                <th className="py-2 px-2 text-right">CE IV</th>
                <th className="py-2 px-3 text-center bg-[#151F35] text-amber-300">Strike</th>
                <th className="py-2 px-2 text-left">PE IV</th>
                <th className="py-2 px-2 text-left">PE Delta</th>
                <th className="py-2 px-2 text-left">PE Theta</th>
                <th className="py-2 px-2 text-left">PE Vega</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1E293B]/60">
              {chain.rows.map((r) => (
                <tr key={r.strike_price} className={r.is_atm ? 'bg-amber-500/10' : ''}>
                  <td className="py-1.5 px-2 text-right">{r.ce.delta?.toFixed(3) ?? 'N/A'}</td>
                  <td className="py-1.5 px-2 text-right">{r.ce.theta?.toFixed(2) ?? 'N/A'}</td>
                  <td className="py-1.5 px-2 text-right">{r.ce.vega?.toFixed(2) ?? 'N/A'}</td>
                  <td className="py-1.5 px-2 text-right">{r.ce.iv != null ? `${r.ce.iv.toFixed(1)}%` : 'N/A'}</td>
                  <td className="py-1.5 px-3 text-center font-bold text-amber-300 bg-[#12192B]">{r.strike_price}</td>
                  <td className="py-1.5 px-2 text-left">{r.pe.iv != null ? `${r.pe.iv.toFixed(1)}%` : 'N/A'}</td>
                  <td className="py-1.5 px-2 text-left">{r.pe.delta?.toFixed(3) ?? 'N/A'}</td>
                  <td className="py-1.5 px-2 text-left">{r.pe.theta?.toFixed(2) ?? 'N/A'}</td>
                  <td className="py-1.5 px-2 text-left">{r.pe.vega?.toFixed(2) ?? 'N/A'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  if (activeTab === 'STRATEGY_SIMULATOR') {
    return (
      <div className="rounded-xl bg-[#0B101D] border border-[#1E293B] p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-white">Strategy Simulator (On-Demand)</h3>
          <div className="flex gap-1.5 text-xs font-mono">
            {['Long Straddle', 'Short Straddle', 'Iron Condor', 'Bull Call Spread'].map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setStrategy(s)}
                className={`px-2.5 py-1 rounded border ${
                  strategy === s ? 'bg-cyan-500 text-slate-950 border-cyan-400 font-bold' : 'bg-[#070B14] text-slate-300 border-[#26324A]'
                }`}
              >
                {s}
              </button>
            ))}
          </div>
        </div>
        {payoffLoading ? (
          <div className="text-xs text-cyan-300 font-mono">Calculating strategy payoff...</div>
        ) : payoff ? (
          <div className="space-y-2 text-xs font-mono">
            <div className="flex gap-6">
              <span>Max Profit: <strong className="text-emerald-400">{payoff.max_profit}</strong></span>
              <span>Max Loss: <strong className="text-rose-400">{payoff.max_loss}</strong></span>
            </div>
            <div className="grid grid-cols-4 sm:grid-cols-6 gap-1.5">
              {(payoff.curve || []).map((pt: any) => (
                <div key={pt.price} className="p-1.5 rounded bg-[#070B14] border border-[#1E293B] text-center">
                  <div className="text-slate-400 text-[10px]">{pt.price}</div>
                  <div className={pt.pnl >= 0 ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}>
                    {pt.pnl >= 0 ? '+' : ''}{pt.pnl}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ) : null}
      </div>
    );
  }

  if (activeTab === 'REGIME_VWAP') {
    return (
      <div className="rounded-xl bg-[#0B101D] border border-[#1E293B] p-4 space-y-2 text-xs font-mono">
        <h3 className="text-sm font-bold text-white font-sans">Regime &amp; Price Action Summary</h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="p-3 rounded-lg bg-[#070B14] border border-[#1E293B]">
            <div className="text-slate-400">Heuristic Direction</div>
            <div className="text-base font-bold text-cyan-300">{chain.totals.market_direction}</div>
          </div>
          <div className="p-3 rounded-lg bg-[#070B14] border border-[#1E293B]">
            <div className="text-slate-400">ATM Quant Score</div>
            <div className="text-base font-bold text-white">{chain.totals.atm_quant_score}</div>
          </div>
          <div className="p-3 rounded-lg bg-[#070B14] border border-[#1E293B]">
            <div className="text-slate-400">ATM IV</div>
            <div className="text-base font-bold text-amber-300">{chain.exposures?.atm_iv_pct ?? 'N/A'}%</div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-xl bg-[#0B101D] border border-[#1E293B] p-4 space-y-2 text-xs font-mono">
      <h3 className="text-sm font-bold text-white font-sans">Monitor &amp; Feed Health Alerts</h3>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div>WS State: <strong className="text-cyan-300">{chain.feed_status?.connection_state}</strong></div>
        <div>Auth: <strong className="text-emerald-400">{chain.feed_status?.authentication_status}</strong></div>
        <div>Active Subs: <strong className="text-white">{chain.feed_status?.active_subscriptions}</strong></div>
        <div>Messages: <strong className="text-white">{chain.feed_status?.ws_messages_received}</strong></div>
      </div>
    </div>
  );
};
