import React from "react";
import { TEST_IDS } from "@/constants/testIds";

const fmt = (v, d = 4) => (v ?? 0).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });
const time = (ts) => new Date(ts).toLocaleString([], { month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });

export default function TradeLog({ trades }) {
  return (
    <div data-testid={TEST_IDS.tradeLog} className="bg-[#121212] border border-[#27272A]">
      <div className="px-5 py-4 border-b border-[#27272A] flex items-center justify-between">
        <div className="font-heading text-lg">Trade Log</div>
        <div className="text-xs text-zinc-500 font-mono uppercase tracking-widest">{trades?.length || 0} entries</div>
      </div>
      <div className="overflow-x-auto max-h-[360px] overflow-y-auto">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-[#121212]">
            <tr className="text-zinc-500 text-xs uppercase tracking-wider">
              <th className="text-left px-5 py-2 font-normal">Time</th>
              <th className="text-left px-3 py-2 font-normal">Symbol</th>
              <th className="text-left px-3 py-2 font-normal">Side</th>
              <th className="text-right px-3 py-2 font-normal">Qty</th>
              <th className="text-right px-3 py-2 font-normal">Price</th>
              <th className="text-right px-3 py-2 font-normal">USDC</th>
              <th className="text-left px-5 py-2 font-normal">Reason</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {(!trades || trades.length === 0) && (
              <tr><td colSpan={7} className="px-5 py-10 text-center text-zinc-500 text-sm">No trades yet.</td></tr>
            )}
            {trades?.map((t) => (
              <tr key={t.id} className="border-t border-[#27272A]/50 hover:bg-[#1E1E1E]">
                <td className="px-5 py-2 text-zinc-500 text-xs whitespace-nowrap">{time(t.timestamp)}</td>
                <td className="px-3 py-2">{t.symbol}<span className="text-zinc-600">/USDC</span></td>
                <td className={`px-3 py-2 font-medium ${t.side === "BUY" ? "text-emerald-400" : "text-red-400"}`}>{t.side}</td>
                <td className="px-3 py-2 text-right text-zinc-300">{fmt(t.qty, 4)}</td>
                <td className="px-3 py-2 text-right text-zinc-300">{fmt(t.price, 4)}</td>
                <td className="px-3 py-2 text-right">{fmt(t.usdc_value, 2)}</td>
                <td className="px-5 py-2 text-xs text-zinc-400 max-w-[400px] truncate" title={t.reason}>{t.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
