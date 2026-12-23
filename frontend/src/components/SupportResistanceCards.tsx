import React from 'react';
import type { OptionChainPayload, SRCardData } from '../types';
import { formatIndianNumber, formatPrice } from '../services/api';

interface Props {
  chain: OptionChainPayload | null;
  useLakhCrore: boolean;
}

export const SupportResistanceCards: React.FC<Props> = ({ chain, useLakhCrore }) => {
  const sr = chain?.support_resistance;
  const atmRow = chain?.rows?.find((r) => r.is_atm);

  const atmCard: SRCardData | null = atmRow
    ? {
        strike: atmRow.strike_price,
        total_oi: (atmRow.ce.oi ?? 0) + (atmRow.pe.oi ?? 0),
        oi_change: (atmRow.ce.oi_change ?? 0) + (atmRow.pe.oi_change ?? 0),
        ltp: atmRow.ce.ltp,
        price_change: atmRow.ce.change,
        volume: (atmRow.ce.volume ?? 0) + (atmRow.pe.volume ?? 0),
        buildup: `${atmRow.ce_pattern_code} / ${atmRow.pe_pattern_code}`,
        pattern_code: atmRow.market_view,
        strength_score: atmRow.quant_score,
        last_updated_ist: chain?.server_timestamp_ist || 'N/A',
        reason: 'At-The-Money Strike',
      }
    : null;

  const items = [
    {
      key: 'R2',
      title: 'R2 — Secondary Resistance',
      data: sr?.r2 ?? null,
      containerCls: 'bg-[#1D0C12] border-rose-900/80',
      badgeCls: 'bg-rose-950 text-rose-300 border-rose-800',
      strikeCls: 'text-rose-300',
    },
    {
      key: 'R1',
      title: 'R1 — Primary Resistance',
      data: sr?.r1 ?? null,
      containerCls: 'bg-[#180E16] border-rose-600/60',
      badgeCls: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
      strikeCls: 'text-rose-400',
    },
    {
      key: 'ATM',
      title: 'ATM — At-The-Money Strike',
      data: atmCard,
      containerCls: 'bg-[#1A160B] border-amber-500/60',
      badgeCls: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
      strikeCls: 'text-amber-300',
    },
    {
      key: 'S1',
      title: 'S1 — Primary Support',
      data: sr?.s1 ?? null,
      containerCls: 'bg-[#0C1A16] border-emerald-600/60',
      badgeCls: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
      strikeCls: 'text-emerald-400',
    },
    {
      key: 'S2',
      title: 'S2 — Secondary Support',
      data: sr?.s2 ?? null,
      containerCls: 'bg-[#091511] border-emerald-900/80',
      badgeCls: 'bg-emerald-950 text-emerald-300 border-emerald-800',
      strikeCls: 'text-emerald-300',
    },
  ];

  return (
    <section className="space-y-1.5">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
        {items.map((item) => {
          const d = item.data;
          return (
            <div key={item.key} className={`rounded-xl border p-3 ${item.containerCls}`}>
              <div className="flex items-center justify-between gap-2 mb-1.5">
                <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${item.badgeCls}`}>
                  {item.title}
                </span>
                <span className="text-[10px] font-mono text-slate-400">
                  {item.key === 'ATM'
                    ? `Score: ${d?.strength_score ?? 'N/A'}`
                    : d?.strength_score != null
                    ? `Str: ${d.strength_score}%`
                    : 'N/A'}
                </span>
              </div>

              <div className={`text-xl font-black font-mono tabular-nums ${item.strikeCls}`}>
                {d ? d.strike.toLocaleString('en-IN') : 'N/A'}
              </div>

              {d ? (
                <div className="mt-2 grid grid-cols-2 gap-x-2 gap-y-1 text-[11px] font-mono">
                  <div className="text-slate-400">
                    OI: <span className="text-slate-200">{formatIndianNumber(d.total_oi, useLakhCrore)}</span>
                  </div>
                  <div className="text-slate-400 text-right">
                    Chg OI:{' '}
                    <span className={(d.oi_change ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                      {(d.oi_change ?? 0) > 0 ? '+' : ''}
                      {formatIndianNumber(d.oi_change, useLakhCrore)}
                    </span>
                  </div>
                  <div className="text-slate-400">
                    Prem: <span className="text-slate-200">{formatPrice(d.ltp)}</span>
                  </div>
                  <div className="text-slate-400 text-right">
                    Chg:{' '}
                    <span className={(d.price_change ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                      {d.price_change != null ? `${d.price_change > 0 ? '+' : ''}${d.price_change.toFixed(2)}` : 'N/A'}
                    </span>
                  </div>
                  <div className="col-span-2 flex items-center justify-between pt-1 border-t border-white/10 text-[10px]">
                    <span className="text-cyan-300 font-semibold truncate">{d.buildup}</span>
                    <span className="text-slate-500">{d.last_updated_ist}</span>
                  </div>
                </div>
              ) : (
                <div className="mt-2 text-xs text-slate-500 font-mono">No reliable level detected</div>
              )}
            </div>
          );
        })}
      </div>
      <p className="text-[10px] text-slate-500">
        {sr?.disclaimer || 'Analytical estimates based on OI, OI change, premium movement, volume & ATM distance; not guaranteed levels.'}
      </p>
    </section>
  );
};
