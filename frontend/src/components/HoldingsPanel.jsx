import React from "react";
import { TEST_IDS } from "@/constants/testIds";

const fmt = (v, d = 4) => (v ?? 0).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });

export default function HoldingsPanel({ summary }) {
  const holdings = summary?.holdings || [];
  return (
    <div data-testid={TEST_IDS.holdingsPanel} className="bg-[#121212] border border-[#27272A]">
      <div className="px-5 py-4 border-b border-[#27272A] flex items-center justify-between">
        <div className="font-heading text-lg">Open Positions</div>
        <div className="text-xs text-zinc-500 font-mono uppercase tracking-widest">
          {holdings.length} / {summary?.max_concurrent || 0}
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-zinc-500 text-xs uppercase tracking-wider">
              <th className="text-left px-5 py-2 font-normal">Symbol</th>
              <th className="text-right px-3 py-2 font-normal">Qty</th>
              <th className="text-right px-3 py-2 font-normal">Entry</th>
              <th className="text-right px-3 py-2 font-normal">Mark</th>
              <th className="text-right px-3 py-2 font-normal">Value USDC</th>
              <th className="text-right px-3 py-2 font-normal">Stop</th>
              <th className="text-right px-3 py-2 font-normal">TP</th>
              <th className="text-right px-5 py-2 font-normal">PnL USDC</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {holdings.length === 0 && (
              <tr><td colSpan={8} className="px-5 py-8 text-center text-zinc-500 text-sm">
                No open positions. Bot is holding USDC in reserve.
              </td></tr>
            )}
            {holdings.map((h) => (
              <tr key={h.id} className="border-t border-[#27272A]/50 hover:bg-[#1E1E1E]">
                <td className="px-5 py-3 text-white">{h.symbol}<span className="text-zinc-500">/USDC</span></td>
                <td className="px-3 py-3 text-right">{fmt(h.qty, 4)}</td>
                <td className="px-3 py-3 text-right text-zinc-400">{fmt(h.entry_price, 4)}</td>
                <td className="px-3 py-3 text-right">{fmt(h.current_price, 4)}</td>
                <td className="px-3 py-3 text-right">{fmt(h.usdc_value, 2)}</td>
                <td className="px-3 py-3 text-right text-red-400/80">{fmt(h.stop_loss, 4)}</td>
                <td className="px-3 py-3 text-right text-emerald-400/80">{h.take_profit ? fmt(h.take_profit, 4) : "—"}</td>
                <td className={`px-5 py-3 text-right ${h.unrealized_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {h.unrealized_pnl >= 0 ? "+" : ""}{fmt(h.unrealized_pnl, 2)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
