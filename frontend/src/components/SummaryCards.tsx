import React from 'react';
import type { OptionChainPayload } from '../types';

interface Props {
  chain: OptionChainPayload | null;
  liveSpot: number | null;
}

export const SummaryCards: React.FC<Props> = ({ chain, liveSpot }) => {
  const spot = liveSpot ?? chain?.spot_price ?? null;
  const totals = chain?.totals;
  const sr = chain?.support_resistance;
  const gex = chain?.exposures?.net_gex_cr;
  const score = totals?.atm_quant_score ?? null;
  const direction = totals?.market_direction || 'N/A';

  const dirColor =
    direction.includes('Strong Bullish')
      ? 'text-emerald-300'
      : direction.includes('Bullish')
      ? 'text-emerald-400'
      : direction.includes('Strong Bearish')
      ? 'text-rose-300'
      : direction.includes('Bearish')
      ? 'text-rose-400'
      : 'text-amber-300';

  const cards = [
    {
      label: 'NIFTY Spot Price',
      value: spot != null ? spot.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : 'N/A',
      badge: liveSpot != null ? 'WS LIVE' : 'REST',
      badgeCls: liveSpot != null ? 'text-emerald-400 bg-emerald-500/10' : 'text-sky-400 bg-sky-500/10',
      valCls: 'text-cyan-300',
    },
    {
      label: 'ATM Strike',
      value: chain?.atm_strike != null ? chain.atm_strike.toLocaleString('en-IN') : 'N/A',
      badge: 'STRIKE',
      badgeCls: 'text-amber-300 bg-amber-500/10',
      valCls: 'text-amber-300',
    },
    {
      label: 'Total OI PCR',
      value: totals?.oi_pcr != null ? totals.oi_pcr.toFixed(2) : 'N/A',
      badge: 'FULL CHAIN',
      badgeCls: 'text-slate-300 bg-slate-800',
      valCls: totals?.oi_pcr != null && totals.oi_pcr >= 1 ? 'text-emerald-400' : 'text-rose-400',
    },
    {
      label: 'Volume PCR',
      value: totals?.vol_pcr != null ? totals.vol_pcr.toFixed(2) : 'N/A',
      badge: 'FULL CHAIN',
      badgeCls: 'text-slate-300 bg-slate-800',
      valCls: totals?.vol_pcr != null && totals.vol_pcr >= 1 ? 'text-emerald-400' : 'text-rose-400',
    },
    {
      label: 'Max Pain Strike',
      value: chain?.max_pain?.max_pain_strike != null ? chain.max_pain.max_pain_strike.toLocaleString('en-IN') : 'N/A',
      badge: 'REST CHAIN',
      badgeCls: 'text-sky-400 bg-sky-500/10',
      valCls: 'text-white',
    },
    {
      label: 'Net Gamma Exposure',
      value: gex != null ? `${gex > 0 ? '+' : ''}${gex.toFixed(2)} Cr` : 'N/A',
      badge: 'CONDITIONAL',
      badgeCls: 'text-slate-400 bg-slate-800',
      valCls: gex != null ? (gex >= 0 ? 'text-emerald-300' : 'text-rose-300') : 'text-slate-500',
    },
    {
      label: 'OI Support (S1)',
      value: sr?.s1?.strike != null ? sr.s1.strike.toLocaleString('en-IN') : 'N/A',
      badge: 'SUPPORT',
      badgeCls: 'text-emerald-400 bg-emerald-500/10',
      valCls: 'text-emerald-400',
    },
    {
      label: 'OI Resistance (R1)',
      value: sr?.r1?.strike != null ? sr.r1.strike.toLocaleString('en-IN') : 'N/A',
      badge: 'RESISTANCE',
      badgeCls: 'text-rose-400 bg-rose-500/10',
      valCls: 'text-rose-400',
    },
    {
      label: 'ATM Quant Score',
      value: score != null ? `${score > 0 ? '+' : ''}${score}` : 'N/A',
      badge: chain?.analysis_interval?.toUpperCase() || '5M',
      badgeCls: 'text-cyan-300 bg-cyan-500/10',
      valCls: dirColor,
    },
    {
      label: 'Market Direction',
      value: direction,
      badge: 'HEURISTIC',
      badgeCls: 'text-slate-400 bg-slate-800',
      valCls: dirColor,
    },
  ];

  return (
    <section className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 xl:grid-cols-10 gap-2">
      {cards.map((c) => (
        <div
          key={c.label}
          className="rounded-lg bg-[#0D1322] border border-[#1E293B] px-2.5 py-2 flex flex-col justify-between"
        >
          <div className="flex items-center justify-between gap-1">
            <span className="text-[10px] uppercase tracking-wider text-slate-400 truncate">{c.label}</span>
            <span className={`text-[9px] px-1 py-0.2 rounded font-mono font-semibold ${c.badgeCls}`}>{c.badge}</span>
          </div>
          <div className={`text-sm font-bold font-mono tabular-nums mt-1 truncate ${c.valCls}`}>
            {c.value}
          </div>
        </div>
      ))}
    </section>
  );
};
