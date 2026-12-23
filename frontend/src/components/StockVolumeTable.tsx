import React from 'react';
import type { RvolMode, StockRecord, StocksGroup, VolumeTimeframe } from '../types';
import { formatIndianNumber, formatPrice } from '../services/api';

interface Props {
  title: string;
  subtitle: string;
  accentColor: 'amber' | 'cyan';
  group: StocksGroup | null;
  weightSourceDate: string;
  volumeTf: VolumeTimeframe;
  onVolumeTfChange: (tf: VolumeTimeframe) => void;
  rvolMode: RvolMode;
  onRvolModeChange: (m: RvolMode) => void;
  useLakhCrore: boolean;
  onSelectStock: (instrumentKey: string, label: string) => void;
}

export const StockVolumeTable: React.FC<Props> = ({
  title,
  subtitle,
  accentColor,
  group,
  weightSourceDate,
  volumeTf,
  onVolumeTfChange,
  rvolMode,
  onRvolModeChange,
  useLakhCrore,
  onSelectStock,
}) => {
  const stocks = group?.stocks || [];
  const contrib = group?.combined_index_point_contribution;

  return (
    <section className="rounded-xl bg-[#0D1322] border border-[#1E293B] p-4 space-y-3">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-3 border-b border-[#1E293B]">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-bold text-white">{title}</h2>
            <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-semibold border ${
              accentColor === 'amber'
                ? 'bg-amber-500/10 text-amber-300 border-amber-500/30'
                : 'bg-cyan-500/10 text-cyan-300 border-cyan-500/30'
            }`}>
              Shared Feed Store • Weights {weightSourceDate}
            </span>
          </div>
          <p className="text-xs text-slate-400 mt-0.5">{subtitle}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* Volume Timeframe Switcher */}
          <div className="flex items-center bg-[#070B14] border border-[#26324A] rounded-lg p-0.5 text-[11px] font-mono">
            {([
              ['1m', '1m'],
              ['5m', '5m'],
              ['15m', '15m'],
              ['30m', '30m'],
              ['full', 'Full Session'],
            ] as [VolumeTimeframe, string][]).map(([val, label]) => (
              <button
                key={val}
                type="button"
                onClick={() => onVolumeTfChange(val)}
                className={`px-2 py-1 rounded transition-colors ${
                  volumeTf === val ? 'bg-cyan-500 text-slate-950 font-bold' : 'text-slate-400 hover:text-white'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {/* RVOL Mode Switcher */}
          <div className="flex items-center bg-[#070B14] border border-[#26324A] rounded-lg p-0.5 text-[11px] font-mono">
            <button
              type="button"
              onClick={() => onRvolModeChange('time_adjusted')}
              className={`px-2 py-1 rounded transition-colors ${
                rvolMode === 'time_adjusted' ? 'bg-emerald-600 text-white font-bold' : 'text-slate-400 hover:text-white'
              }`}
              title="Compares current cumulative volume vs average cumulative volume at the same IST time over the previous 6 sessions"
            >
              Time-Adj RVOL
            </button>
            <button
              type="button"
              onClick={() => onRvolModeChange('full_day')}
              className={`px-2 py-1 rounded transition-colors ${
                rvolMode === 'full_day' ? 'bg-emerald-600 text-white font-bold' : 'text-slate-400 hover:text-white'
              }`}
              title="Compares current cumulative volume vs average full-day volume of the previous 6 completed sessions"
            >
              Full-Day RVOL
            </button>
          </div>

          {/* Combined Metrics */}
          <div className="flex items-center gap-4 bg-[#121A2E] px-3 py-1.5 rounded-lg border border-[#26324A] text-xs font-mono">
            <div>
              <span className="text-[10px] text-slate-400 block uppercase">Combined Weight</span>
              <strong className="text-white">{group ? `${group.combined_weight_pct.toFixed(2)}%` : 'N/A'}</strong>
            </div>
            <div className="border-l border-[#26324A] pl-3">
              <span className="text-[10px] text-slate-400 block uppercase">Est. NIFTY Impact</span>
              <strong className={contrib != null ? (contrib >= 0 ? 'text-emerald-400' : 'text-rose-400') : 'text-slate-400'}>
                {contrib != null ? `${contrib >= 0 ? '+' : ''}${contrib.toFixed(2)} pts` : 'N/A'}
              </strong>
            </div>
          </div>
        </div>
      </div>

      {/* Table */}
      <div className="overflow-x-auto rounded-lg border border-[#1E293B]">
        <table className="w-full text-left text-xs">
          <thead className="bg-[#0F172A] text-slate-400 text-[10px] uppercase font-mono tracking-wider border-b border-[#1E293B]">
            <tr>
              <th className="py-2 px-2.5">Rank</th>
              <th className="py-2 px-2.5">Symbol</th>
              <th className="py-2 px-2.5">Company</th>
              <th className="py-2 px-2.5 text-right">Weight (%)</th>
              <th className="py-2 px-2.5 text-right">LTP</th>
              <th className="py-2 px-2.5 text-right">Chg (%)</th>
              <th className="py-2 px-2.5 text-right text-cyan-300">
                {volumeTf === 'full' ? 'Session Vol' : `${volumeTf} Vol`}
              </th>
              <th className="py-2 px-2.5 text-right">6-Sess Avg Vol</th>
              <th className="py-2 px-2.5 text-right">RVOL</th>
              <th className="py-2 px-2.5 text-center">6+1 Session Bars</th>
              <th className="py-2 px-2.5 text-right">Index Contrib (pts)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#1E293B]/70 font-mono tabular-nums text-[11px]">
            {stocks.length === 0 ? (
              <tr>
                <td colSpan={11} className="py-6 text-center text-slate-400">
                  Loading verified stock volume &amp; quote data...
                </td>
              </tr>
            ) : (
              stocks.map((st: StockRecord) => {
                const isPos = (st.price_change_pct ?? 0) >= 0;
                const displayVol =
                  volumeTf === 'full'
                    ? st.session_volume
                    : st.interval_volumes?.[volumeTf] ?? null;

                const rvol = rvolMode === 'time_adjusted' ? st.time_adjusted_rvol : st.full_day_rvol;
                const rvolCls =
                  rvol == null
                    ? 'text-slate-500 bg-slate-800'
                    : rvol >= 1.5
                    ? 'text-purple-300 bg-purple-500/20'
                    : rvol >= 1.1
                    ? 'text-emerald-300 bg-emerald-500/20'
                    : 'text-slate-300 bg-slate-700/40';

                const maxBarVol = Math.max(
                  ...st.volume_bars.map((b) => b.volume ?? 0),
                  1,
                );

                return (
                  <tr key={st.symbol} className="hover:bg-slate-800/40 transition-colors">
                    <td className="py-2 px-2.5 text-slate-500">{st.rank}</td>
                    <td className="py-2 px-2.5 font-sans">
                      <button
                        type="button"
                        onClick={() => onSelectStock(st.instrument_key, st.symbol)}
                        className="font-bold text-cyan-400 hover:underline text-left"
                        title="Click to open live stock chart"
                      >
                        {st.symbol}
                      </button>
                      <div className="text-[9px] text-slate-500 font-mono">{st.last_updated_ist}</div>
                    </td>
                    <td className="py-2 px-2.5 font-sans text-slate-300 truncate max-w-[150px]">{st.company_name}</td>
                    <td className="py-2 px-2.5 text-right text-white font-semibold">{st.weight_pct.toFixed(2)}%</td>
                    <td className="py-2 px-2.5 text-right text-white font-bold">{formatPrice(st.ltp)}</td>
                    <td className={`py-2 px-2.5 text-right font-bold ${st.price_change_pct == null ? 'text-slate-500' : isPos ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {st.price_change_pct != null ? `${isPos ? '+' : ''}${st.price_change_pct.toFixed(2)}%` : 'N/A'}
                    </td>
                    <td className="py-2 px-2.5 text-right text-cyan-300 font-semibold">
                      {formatIndianNumber(displayVol, useLakhCrore)}
                    </td>
                    <td className="py-2 px-2.5 text-right text-slate-300">
                      {formatIndianNumber(
                        rvolMode === 'time_adjusted' ? st.time_adjusted_avg_volume : st.six_session_avg_volume,
                        useLakhCrore,
                      )}
                    </td>
                    <td className="py-2 px-2.5 text-right">
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${rvolCls}`}
                        title={rvol == null ? st.rvol_unavailable_reason || 'Unavailable' : `${rvolMode} RVOL`}
                      >
                        {rvol != null ? `${rvol.toFixed(2)}x` : 'N/A'}
                      </span>
                    </td>
                    <td className="py-2 px-2.5">
                      <div className="flex items-end justify-center gap-1 h-6 w-28 mx-auto">
                        {st.volume_bars.map((bar, bi) => {
                          const v = bar.volume ?? 0;
                          const hPct = bar.volume != null ? Math.max(15, Math.min(100, Math.round((v / maxBarVol) * 100))) : 10;
                          const barColor = bar.is_today
                            ? isPos
                              ? 'bg-emerald-400'
                              : 'bg-rose-400'
                            : 'bg-slate-600 hover:bg-slate-400';
                          const tooltip = `${bar.date} (${bar.is_today ? 'Today Live' : 'Historical'})\nVol: ${formatIndianNumber(bar.volume, useLakhCrore)}\nChg: ${bar.price_change_pct != null ? `${bar.price_change_pct > 0 ? '+' : ''}${bar.price_change_pct}%` : 'N/A'}\nRel Avg: ${bar.relative_to_avg != null ? `${bar.relative_to_avg}x` : 'N/A'}`;
                          return (
                            <div
                              key={`${bar.date}-${bi}`}
                              title={tooltip}
                              className={`w-2.5 rounded-t ${barColor}`}
                              style={{ height: `${hPct}%` }}
                            />
                          );
                        })}
                      </div>
                    </td>
                    <td className="py-2 px-2.5 text-right">
                      <span className={`font-bold ${st.index_point_contribution == null ? 'text-slate-500' : st.index_point_contribution >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {st.index_point_contribution != null
                          ? `${st.index_point_contribution >= 0 ? '+' : ''}${st.index_point_contribution.toFixed(2)} pts`
                          : 'N/A'}
                      </span>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
};
