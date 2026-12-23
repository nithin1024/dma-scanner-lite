import React, { useMemo } from 'react';
import type { OptionChainPayload, OptionStrikeRow } from '../types';
import { formatIndianNumber } from '../services/api';

interface RowProps {
  row: OptionStrikeRow;
  isAtm: boolean;
  isS1: boolean;
  isS2: boolean;
  isR1: boolean;
  isR2: boolean;
  isMaxCeOi: boolean;
  isMaxPeOi: boolean;
  useLakhCrore: boolean;
  onSelectChart: (instrumentKey: string, label: string) => void;
}

const patternBadge = (code: string) => {
  switch (code) {
    case 'LB':
      return 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40';
    case 'SC':
      return 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40';
    case 'SB':
      return 'bg-rose-500/20 text-rose-300 border-rose-500/40';
    case 'LU':
      return 'bg-amber-500/20 text-amber-300 border-amber-500/40';
    default:
      return 'bg-slate-800 text-slate-400 border-slate-700';
  }
};

const MemoRow = React.memo<RowProps>(({
  row,
  isAtm,
  isS1,
  isS2,
  isR1,
  isR2,
  isMaxCeOi,
  isMaxPeOi,
  useLakhCrore,
  onSelectChart,
}) => {
  const ceItm = row.ce.classification === 'ITM';
  const peItm = row.pe.classification === 'ITM';

  const rowHighlight = isAtm
    ? 'bg-amber-500/15'
    : isS1 || isS2
    ? 'bg-emerald-500/10'
    : isR1 || isR2
    ? 'bg-rose-500/10'
    : '';

  const strikeBadge = isAtm
    ? 'bg-amber-500 text-slate-950 font-black'
    : isS1
    ? 'bg-emerald-600 text-white font-bold'
    : isS2
    ? 'bg-emerald-800 text-emerald-100 font-bold'
    : isR1
    ? 'bg-rose-600 text-white font-bold'
    : isR2
    ? 'bg-rose-900 text-rose-100 font-bold'
    : 'bg-[#12192B] text-white font-bold';

  const scoreCls =
    row.quant_score >= 4
      ? 'bg-emerald-700 text-white'
      : row.quant_score >= 2
      ? 'bg-emerald-500/20 text-emerald-300'
      : row.quant_score <= -4
      ? 'bg-rose-800 text-white'
      : row.quant_score <= -2
      ? 'bg-rose-500/20 text-rose-300'
      : 'bg-amber-500/20 text-amber-300';

  const ceBg = ceItm ? 'bg-sky-950/25' : '';
  const peBg = peItm ? 'bg-sky-950/25' : '';

  return (
    <tr className={`border-b border-[#1E293B]/70 hover:bg-slate-800/40 text-[11px] font-mono tabular-nums ${rowHighlight}`}>
      {/* 1. Quant Score */}
      <td className="py-1.5 px-1.5 text-center border-r border-[#1E293B]">
        <span className={`px-1.5 py-0.5 rounded font-bold text-[10px] ${scoreCls}`}>
          {row.quant_score > 0 ? `+${row.quant_score}` : row.quant_score}
        </span>
      </td>
      {/* 2. CE Pattern */}
      <td className={`py-1.5 px-1.5 text-center ${ceBg}`}>
        <span className={`px-1.5 py-0.5 rounded border text-[10px] font-bold ${patternBadge(row.ce_pattern_code)}`}>
          {row.ce_pattern_code}
        </span>
      </td>
      {/* 3. CE Score */}
      <td className={`py-1.5 px-1.5 text-center font-bold ${ceBg} ${row.ce_score > 0 ? 'text-emerald-400' : row.ce_score < 0 ? 'text-rose-400' : 'text-slate-400'}`}>
        {row.ce_score > 0 ? `+${row.ce_score}` : row.ce_score}
      </td>
      {/* 4. CE OI */}
      <td className={`py-1.5 px-1.5 text-right ${ceBg} ${isMaxCeOi ? 'bg-rose-500/25 text-rose-200 font-bold' : 'text-slate-200'}`}>
        {formatIndianNumber(row.ce.oi, useLakhCrore)}
      </td>
      {/* 5. Chg in CE OI */}
      <td className={`py-1.5 px-1.5 text-right ${ceBg} ${(row.ce.oi_change ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
        {row.ce.oi_change != null ? `${row.ce.oi_change > 0 ? '+' : ''}${formatIndianNumber(row.ce.oi_change, useLakhCrore)}` : 'N/A'}
      </td>
      {/* 6. CE Vol */}
      <td className={`py-1.5 px-1.5 text-right text-slate-300 ${ceBg}`}>
        {formatIndianNumber(row.ce.volume, useLakhCrore)}
      </td>
      {/* 7. CE IV */}
      <td className={`py-1.5 px-1.5 text-right text-slate-400 ${ceBg}`}>
        {row.ce.iv != null ? `${row.ce.iv.toFixed(1)}%` : 'N/A'}
      </td>
      {/* 8. CE Delta */}
      <td className={`py-1.5 px-1.5 text-right text-slate-400 ${ceBg}`}>
        {row.ce.delta != null ? row.ce.delta.toFixed(2) : 'N/A'}
      </td>
      {/* 9. CE LTP (Click to open chart) */}
      <td className={`py-1.5 px-2 text-right border-r border-[#1E293B] ${ceBg}`}>
        {row.ce.ltp != null ? (
          <button
            type="button"
            onClick={() => row.ce.instrument_key && onSelectChart(row.ce.instrument_key, `${row.strike_price} CE`)}
            className="text-right hover:underline cursor-pointer"
            title="Click to load CE option chart"
          >
            <div className="font-bold text-white">{row.ce.ltp.toFixed(2)}</div>
            {row.ce.change != null && (
              <div className={`text-[9px] ${row.ce.change >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                {row.ce.change >= 0 ? '+' : ''}{row.ce.change.toFixed(2)}
              </div>
            )}
          </button>
        ) : (
          <span className="text-slate-500">N/A</span>
        )}
      </td>

      {/* 10. Sticky Strike Price */}
      <td className={`py-1.5 px-2.5 text-center sticky left-0 z-10 border-x border-[#26324A] ${strikeBadge}`}>
        <div className="flex items-center justify-center gap-1">
          <span>{row.strike_price}</span>
          {isAtm && <span className="text-[9px] px-1 rounded bg-black/30">ATM</span>}
          {isS1 && <span className="text-[9px] px-1 rounded bg-black/30">S1</span>}
          {isS2 && <span className="text-[9px] px-1 rounded bg-black/30">S2</span>}
          {isR1 && <span className="text-[9px] px-1 rounded bg-black/30">R1</span>}
          {isR2 && <span className="text-[9px] px-1 rounded bg-black/30">R2</span>}
        </div>
      </td>

      {/* 11. PE LTP (Click to open chart) */}
      <td className={`py-1.5 px-2 text-left border-l border-[#1E293B] ${peBg}`}>
        {row.pe.ltp != null ? (
          <button
            type="button"
            onClick={() => row.pe.instrument_key && onSelectChart(row.pe.instrument_key, `${row.strike_price} PE`)}
            className="text-left hover:underline cursor-pointer"
            title="Click to load PE option chart"
          >
            <div className="font-bold text-white">{row.pe.ltp.toFixed(2)}</div>
            {row.pe.change != null && (
              <div className={`text-[9px] ${row.pe.change >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                {row.pe.change >= 0 ? '+' : ''}{row.pe.change.toFixed(2)}
              </div>
            )}
          </button>
        ) : (
          <span className="text-slate-500">N/A</span>
        )}
      </td>
      {/* 12. PE Delta */}
      <td className={`py-1.5 px-1.5 text-left text-slate-400 ${peBg}`}>
        {row.pe.delta != null ? row.pe.delta.toFixed(2) : 'N/A'}
      </td>
      {/* 13. PE IV */}
      <td className={`py-1.5 px-1.5 text-left text-slate-400 ${peBg}`}>
        {row.pe.iv != null ? `${row.pe.iv.toFixed(1)}%` : 'N/A'}
      </td>
      {/* 14. PE Vol */}
      <td className={`py-1.5 px-1.5 text-left text-slate-300 ${peBg}`}>
        {formatIndianNumber(row.pe.volume, useLakhCrore)}
      </td>
      {/* 15. Chg in PE OI */}
      <td className={`py-1.5 px-1.5 text-left ${peBg} ${(row.pe.oi_change ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
        {row.pe.oi_change != null ? `${row.pe.oi_change > 0 ? '+' : ''}${formatIndianNumber(row.pe.oi_change, useLakhCrore)}` : 'N/A'}
      </td>
      {/* 16. PE OI */}
      <td className={`py-1.5 px-1.5 text-left ${peBg} ${isMaxPeOi ? 'bg-emerald-500/25 text-emerald-200 font-bold' : 'text-slate-200'}`}>
        {formatIndianNumber(row.pe.oi, useLakhCrore)}
      </td>
      {/* 17. PE Pattern */}
      <td className={`py-1.5 px-1.5 text-center ${peBg}`}>
        <span className={`px-1.5 py-0.5 rounded border text-[10px] font-bold ${patternBadge(row.pe_pattern_code)}`}>
          {row.pe_pattern_code}
        </span>
      </td>
      {/* 18. PE Score */}
      <td className={`py-1.5 px-1.5 text-center border-r border-[#1E293B] font-bold ${peBg} ${row.pe_score > 0 ? 'text-emerald-400' : row.pe_score < 0 ? 'text-rose-400' : 'text-slate-400'}`}>
        {row.pe_score > 0 ? `+${row.pe_score}` : row.pe_score}
      </td>
      {/* 19. Total Score */}
      <td className="py-1.5 px-1.5 text-center font-bold text-sky-300">
        {row.total_score > 0 ? `+${row.total_score}` : row.total_score}
      </td>
      {/* 20. Market View */}
      <td className="py-1.5 px-2 text-center font-sans">
        <span className={`px-1.5 py-0.5 rounded text-[10px] font-semibold whitespace-nowrap ${scoreCls}`}>
          {row.market_view}
        </span>
      </td>
    </tr>
  );
});

interface TableProps {
  chain: OptionChainPayload;
  useLakhCrore: boolean;
  onSelectChart: (instrumentKey: string, label: string) => void;
}

export const OptionChainTable: React.FC<TableProps> = ({ chain, useLakhCrore, onSelectChart }) => {
  const { maxCeOi, maxPeOi } = useMemo(() => {
    let mCe = 0;
    let mPe = 0;
    for (const r of chain.rows) {
      if ((r.ce.oi ?? 0) > mCe) mCe = r.ce.oi ?? 0;
      if ((r.pe.oi ?? 0) > mPe) mPe = r.pe.oi ?? 0;
    }
    return { maxCeOi: mCe, maxPeOi: mPe };
  }, [chain.rows]);

  const s1Strike = chain.support_resistance?.s1?.strike;
  const s2Strike = chain.support_resistance?.s2?.strike;
  const r1Strike = chain.support_resistance?.r1?.strike;
  const r2Strike = chain.support_resistance?.r2?.strike;

  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400 px-1">
        <div>
          Comparison Period: <strong className="text-cyan-300">{chain.analysis_interval}</strong> ({chain.comparison_source})
        </div>
        <div>Click CE or PE LTP to load contract chart on demand</div>
      </div>

      <div className="overflow-x-auto max-h-[560px] rounded-xl border border-[#1E293B] bg-[#0B101D]">
        <table className="w-full border-collapse text-left">
          <thead className="sticky top-0 z-20 bg-[#0F172A]">
            <tr className="border-b border-[#1E293B] text-[10px] uppercase tracking-wider font-bold">
              <th className="py-2 px-1.5 text-center text-cyan-400 border-r border-[#1E293B]">Score</th>
              <th colSpan={8} className="py-2 px-2 text-center text-emerald-400 border-r border-[#1E293B]">CALLS (CE)</th>
              <th className="py-2 px-2.5 text-center text-amber-300 sticky left-0 z-30 bg-[#151F35] border-x border-[#26324A]">Strike</th>
              <th colSpan={8} className="py-2 px-2 text-center text-rose-400 border-r border-[#1E293B]">PUTS (PE)</th>
              <th colSpan={2} className="py-2 px-2 text-center text-amber-300">Quant Sentiment</th>
            </tr>
            <tr className="border-b border-[#26324A] bg-[#090E1A] text-[10px] text-slate-400">
              <th className="py-1.5 px-1.5 text-center text-cyan-300 border-r border-[#1E293B]">1. Quant Score</th>
              <th className="py-1.5 px-1.5 text-center">2. CE Pattern</th>
              <th className="py-1.5 px-1.5 text-center">3. CE Score</th>
              <th className="py-1.5 px-1.5 text-right">4. CE OI</th>
              <th className="py-1.5 px-1.5 text-right">5. Chg CE OI</th>
              <th className="py-1.5 px-1.5 text-right">6. CE Vol</th>
              <th className="py-1.5 px-1.5 text-right">7. CE IV</th>
              <th className="py-1.5 px-1.5 text-right">8. CE Delta</th>
              <th className="py-1.5 px-2 text-right text-white border-r border-[#1E293B]">9. CE LTP</th>
              <th className="py-1.5 px-2.5 text-center sticky left-0 z-30 bg-[#151F35] text-amber-300 border-x border-[#26324A]">10. Strike</th>
              <th className="py-1.5 px-2 text-left text-white border-l border-[#1E293B]">11. PE LTP</th>
              <th className="py-1.5 px-1.5 text-left">12. PE Delta</th>
              <th className="py-1.5 px-1.5 text-left">13. PE IV</th>
              <th className="py-1.5 px-1.5 text-left">14. PE Vol</th>
              <th className="py-1.5 px-1.5 text-left">15. Chg PE OI</th>
              <th className="py-1.5 px-1.5 text-left">16. PE OI</th>
              <th className="py-1.5 px-1.5 text-center">17. PE Pattern</th>
              <th className="py-1.5 px-1.5 text-center border-r border-[#1E293B]">18. PE Score</th>
              <th className="py-1.5 px-1.5 text-center text-sky-300">19. Total</th>
              <th className="py-1.5 px-2 text-center text-amber-300">20. Market View</th>
            </tr>
          </thead>
          <tbody>
            {chain.rows.map((row) => (
              <MemoRow
                key={row.strike_price}
                row={row}
                isAtm={row.is_atm}
                isS1={s1Strike === row.strike_price}
                isS2={s2Strike === row.strike_price}
                isR1={r1Strike === row.strike_price}
                isR2={r2Strike === row.strike_price}
                isMaxCeOi={maxCeOi > 0 && row.ce.oi === maxCeOi}
                isMaxPeOi={maxPeOi > 0 && row.pe.oi === maxPeOi}
                useLakhCrore={useLakhCrore}
                onSelectChart={onSelectChart}
              />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
