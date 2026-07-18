import React from "react";
import { X } from "lucide-react";

const fmt = (v, d = 4) => (v ?? 0).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });

/**
 * One row in the Open Positions table.
 * Pure presentational; parent owns state + close action.
 */
export default function HoldingRow({ holding, busy, onClose }) {
  const h = holding;
  const pnlTone = h.unrealized_pnl >= 0 ? "text-emerald-400" : "text-red-400";
  return (
    <tr className="border-t border-[#27272A]/50 hover:bg-[#1E1E1E]">
      <td className="px-5 py-3 text-white">
        {h.symbol}<span className="text-zinc-500">/USDC</span>
      </td>
      <td className="px-3 py-3 text-right">{fmt(h.qty, 4)}</td>
      <td className="px-3 py-3 text-right text-zinc-400">{fmt(h.entry_price, 4)}</td>
      <td className="px-3 py-3 text-right">{fmt(h.current_price, 4)}</td>
      <td className="px-3 py-3 text-right">{fmt(h.usdc_value, 2)}</td>
      <td className="px-3 py-3 text-right text-red-400/80">{fmt(h.stop_loss, 4)}</td>
      <td className="px-3 py-3 text-right text-emerald-400/80">
        {h.take_profit ? fmt(h.take_profit, 4) : "—"}
      </td>
      <td className={`px-3 py-3 text-right ${pnlTone}`}>
        {h.unrealized_pnl >= 0 ? "+" : ""}{fmt(h.unrealized_pnl, 2)}
      </td>
      <td className="px-5 py-3 text-right">
        <button
          data-testid={`close-position-btn-${h.symbol}`}
          onClick={() => onClose(h)}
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
}
