import React, { useEffect, useRef, useState } from 'react';
import { createChart, CandlestickSeries, ColorType, type IChartApi } from 'lightweight-charts';
import { X } from 'lucide-react';
import { fetchChartCandles } from '../services/api';

interface Props {
  instrumentKey: string;
  label: string;
  onClose: () => void;
}

export const OnDemandChartModal: React.FC<Props> = ({ instrumentKey, label, onClose }) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const [interval, setInterval] = useState<'1' | '5' | '15' | '30'>('5');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    fetchChartCandles(instrumentKey, interval, controller.signal)
      .then((res) => {
        if (!containerRef.current) return;
        if (chartRef.current) {
          chartRef.current.remove();
          chartRef.current = null;
        }
        const chart = createChart(containerRef.current, {
          layout: {
            background: { type: ColorType.Solid, color: '#070B14' },
            textColor: '#94A3B8',
          },
          grid: {
            vertLines: { color: '#1E293B' },
            horzLines: { color: '#1E293B' },
          },
          width: containerRef.current.clientWidth,
          height: 380,
          timeScale: { timeVisible: true, secondsVisible: false },
        });
        const series = chart.addSeries(CandlestickSeries, {
          upColor: '#10B981',
          downColor: '#F43F5E',
          borderVisible: false,
          wickUpColor: '#10B981',
          wickDownColor: '#F43F5E',
        });
        const data = (res.candles || []).map((c: any) => ({
          time: c.time,
          open: c.open,
          high: c.high,
          low: c.low,
          close: c.close,
        }));
        series.setData(data);
        chart.timeScale().fitContent();
        chartRef.current = chart;
      })
      .catch((err) => {
        if (err.name !== 'AbortError') setError(err.message || 'Chart unavailable');
      })
      .finally(() => setLoading(false));

    return () => {
      controller.abort();
      if (chartRef.current) {
        chartRef.current.remove();
        chartRef.current = null;
      }
    };
  }, [instrumentKey, interval]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <div className="w-full max-w-4xl rounded-xl bg-[#0D1322] border border-[#26324A] p-4 space-y-3">
        <div className="flex items-center justify-between border-b border-[#1E293B] pb-2.5">
          <div>
            <h3 className="text-base font-bold text-white">{label} — On-Demand Chart</h3>
            <p className="text-[11px] font-mono text-slate-400">{instrumentKey}</p>
          </div>
          <div className="flex items-center gap-2">
            {(['1', '5', '15', '30'] as const).map((iv) => (
              <button
                key={iv}
                type="button"
                onClick={() => setInterval(iv)}
                className={`px-2 py-1 rounded text-xs font-mono ${
                  interval === iv ? 'bg-cyan-500 text-slate-950 font-bold' : 'bg-[#070B14] text-slate-300 border border-[#26324A]'
                }`}
              >
                {iv}m
              </button>
            ))}
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg bg-[#070B14] border border-[#26324A] text-slate-300 hover:text-white"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {loading && <div className="py-12 text-center text-xs text-cyan-300 font-mono">Loading Upstox candles...</div>}
        {error && <div className="py-12 text-center text-xs text-rose-400 font-mono">{error}</div>}
        <div ref={containerRef} className={loading || error ? 'hidden' : 'w-full'} />
      </div>
    </div>
  );
};
