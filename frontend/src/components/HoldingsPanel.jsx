import React, { useState } from "react";
import { X } from "lucide-react";
import api from "@/lib/apiClient";
import { toast } from "sonner";
import { TEST_IDS } from "@/constants/testIds";

const fmt = (v, d = 4) => (v ?? 0).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });

export default function HoldingsPanel({ summary, refresh }) {
  const holdings = summary?.holdings || [];
  const [closingId, setClosingId] = useState(null);

  const closeOne = async (h) => {
    const pnl = h.unrealized_pnl ?? 0;
    const sign = pnl >= 0 ? "+" : "";
    if (!window.confirm(
      `Close ${h.symbol} at market?\n\n` +
      `Qty: ${fmt(h.qty, 4)}\n` +
      `Mark: ${fmt(h.current_price, 4)} USDC\n` +
      `Est. PnL: ${sign}${fmt(pnl, 2)} USDC`
    )) return;
    setClosingId(h.id);
    try {
      const { data } = await api.post(`/positions/${h.id}/close`);
      const p = data.realized_pnl_usdc;
      toast.success(`Closed ${data.symbol}: ${p >= 0 ? "+" : ""}${p.toFixed(2)} USDC`);
      refresh?.();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to close position");
    } finally {
      setClosingId(null);
    }
  };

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
              <th className="text-right px-3 py-2 font-normal">PnL USDC</th>
              <th className="text-right px-5 py-2 font-normal">Action</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {holdings.length === 0 && (
              <tr><td colSpan={9} className="px-5 py-8 text-center text-zinc-500 text-sm">
                No open positions. Bot is holding USDC in reserve.
              </td></tr>
            )}
            {holdings.map((h) => {
              const busy = closingId === h.id;
              return (
                <tr key={h.id} className="border-t border-[#27272A]/50 hover:bg-[#1E1E1E]">
                  <td className="px-5 py-3 text-white">{h.symbol}<span className="text-zinc-500">/USDC</span></td>
                  <td className="px-3 py-3 text-right">{fmt(h.qty, 4)}</td>
                  <td className="px-3 py-3 text-right text-zinc-400">{fmt(h.entry_price, 4)}</td>
                  <td className="px-3 py-3 text-right">{fmt(h.current_price, 4)}</td>
                  <td className="px-3 py-3 text-right">{fmt(h.usdc_value, 2)}</td>
                  <td className="px-3 py-3 text-right text-red-400/80">{fmt(h.stop_loss, 4)}</td>
                  <td className="px-3 py-3 text-right text-emerald-400/80">{h.take_profit ? fmt(h.take_profit, 4) : "—"}</td>
                  <td className={`px-3 py-3 text-right ${h.unrealized_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                    {h.unrealized_pnl >= 0 ? "+" : ""}{fmt(h.unrealized_pnl, 2)}
                  </td>
                  <td className="px-5 py-3 text-right">
                    <button
                      data-testid={`close-position-btn-${h.symbol}`}
                      onClick={() => closeOne(h)}
                      disabled={busy}
                      className="inline-flex items-center gap-1 text-xs px-2.5 py-1 border border-red-500/40 text-red-400 hover:bg-red-500/10 hover:border-red-500 uppercase tracking-widest font-mono disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                      title="Close this position at market"
                    >
                      <X className="w-3 h-3" />
                      {busy ? "…" : "Close"}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
