import React from "react";
import { TEST_IDS } from "@/constants/testIds";
import { CheckCircle2, Circle } from "lucide-react";

const fmt = (v, d = 4) => (v ?? 0).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });

export default function StrategySignals({ signals }) {
  return (
    <div data-testid={TEST_IDS.strategySignals} className="bg-[#121212] border border-[#27272A]">
      <div className="px-5 py-4 border-b border-[#27272A] flex items-center justify-between">
        <div className="font-heading text-lg">Signals</div>
        <div className="text-xs text-zinc-500 font-mono uppercase tracking-widest flex items-center gap-2">
          {signals?.[0]?.live_source && <span className="neon-text">● HL LIVE</span>}
          EMA · RSI · MACD · ATR
        </div>
      </div>
      <div className="divide-y divide-[#27272A]/60">
        {(signals || []).map((s) => (
          <div key={s.symbol} className="px-5 py-3 flex items-center gap-4">
            <div className="w-20">
              <div className="text-white font-medium">{s.symbol}</div>
              <div className="text-xs text-zinc-500 font-mono">{fmt(s.price, 4)}</div>
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 text-xs">
                {s.signal
                  ? <CheckCircle2 className="w-3.5 h-3.5 text-[#00F0FF]" />
                  : <Circle className="w-3.5 h-3.5 text-zinc-600" />}
                <span className={s.signal ? "neon-text uppercase tracking-widest font-mono" : "text-zinc-500 uppercase tracking-widest font-mono"}>
                  {s.signal ? "Confirmed" : "Waiting"}
                </span>
              </div>
              <div className="mt-1 text-xs text-zinc-500 truncate">
                {s.reasons.length ? s.reasons.join(" · ") : "No confluence"}
              </div>
            </div>
            <div className="hidden md:block text-right text-xs font-mono text-zinc-500 whitespace-nowrap">
              <div>RSI {s.diagnostics.rsi?.toFixed(1)}</div>
              <div>ATR {s.diagnostics.atr_pct?.toFixed(2)}%</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
