import React, { useState } from "react";
import { X, AlertTriangle, RefreshCcw } from "lucide-react";
import api from "@/lib/apiClient";
import { toast } from "sonner";
import { TEST_IDS } from "@/constants/testIds";

const fmt = (v, d = 4) => (v ?? 0).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });

export default function HoldingsPanel({ summary, refresh }) {
  const holdings = summary?.holdings || [];
  const [closingId, setClosingId] = useState(null);
  const [reconciling, setReconciling] = useState(false);
  const isLive = summary?.mode === "live";

  const closeOne = async (h, force = false) => {
    if (!force) {
      const pnl = h.unrealized_pnl ?? 0;
      const sign = pnl >= 0 ? "+" : "";
      if (!window.confirm(
        `Close ${h.symbol} at market?\n\n` +
        `Qty: ${fmt(h.qty, 4)}\nMark: ${fmt(h.current_price, 4)} USDC\n` +
        `Est. PnL: ${sign}${fmt(pnl, 2)} USDC`
      )) return;
    }
    setClosingId(h.id);
    try {
      const url = force ? `/positions/${h.id}/close?force=true` : `/positions/${h.id}/close`;
      const { data } = await api.post(url);
      if (data.forced) {
        toast.success(`${data.symbol} force-closed in DB only (no HL sell)`);
      } else {
        const p = data.realized_pnl_usdc;
        toast.success(`Closed ${data.symbol}: ${p >= 0 ? "+" : ""}${p.toFixed(2)} USDC`);
      }
      refresh?.();
    } catch (e) {
      const detail = e.response?.data?.detail || "Failed to close position";
      // If live sell rejected, offer force-close fallback
      if (isLive && !force && (e.response?.status === 502 || /rejected|does not exist|Live sell/i.test(detail))) {
        if (window.confirm(
          `Hyperliquid rejected the sell:\n\n${detail}\n\n` +
          `This usually means the coin isn't actually held on your HL wallet (a ghost position). ` +
          `Force-close ${h.symbol} in the app database only?`
        )) {
          setClosingId(null);
          return closeOne(h, true);
        }
      }
      toast.error(detail);
    } finally {
      setClosingId(null);
    }
  };

  const reconcile = async () => {
    if (!isLive) {
      toast.info("Reconcile only applies in LIVE mode.");
      return;
    }
    if (!window.confirm(
      "Reconcile open positions with Hyperliquid?\n\n" +
      "This checks your real HL wallet balance for each open position. Any position " +
      "that isn't actually held on HL (ghost positions) will be force-closed in the app."
    )) return;
    setReconciling(true);
    try {
      const { data } = await api.post("/positions/reconcile", { auto_close: true });
      if (data.closed > 0) {
        toast.success(`Reconciled: ${data.closed} ghost position(s) force-closed`);
      } else if (data.checked === 0) {
        toast.info("No open positions to reconcile");
      } else {
        toast.success(`All ${data.checked} position(s) match Hyperliquid balances`);
      }
      refresh?.();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Reconcile failed");
    } finally {
      setReconciling(false);
    }
  };

  return (
    <div data-testid={TEST_IDS.holdingsPanel} className="card">
      <div className="px-5 py-4 border-b border-[#27272A] flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="font-heading text-lg">Open Positions</div>
          <div className="text-[10px] text-zinc-500 font-mono uppercase tracking-[0.18em]">
            {holdings.length} / {summary?.max_concurrent || 0}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {isLive && holdings.length > 0 && (
            <button
              data-testid="reconcile-positions-btn"
              onClick={reconcile}
              disabled={reconciling}
              className="inline-flex items-center gap-1.5 text-[10px] px-2.5 py-1.5 border border-amber-500/40 text-amber-300 hover:bg-amber-500/10 hover:border-amber-500 uppercase tracking-[0.18em] font-mono disabled:opacity-40 transition-colors"
              title="Match DB positions against actual HL spot balances; force-close ghosts"
            >
              <RefreshCcw className={`w-3 h-3 ${reconciling ? "animate-spin" : ""}`} />
              {reconciling ? "Reconciling…" : "Reconcile w/ HL"}
            </button>
          )}
        </div>
      </div>
      {isLive && holdings.length > 0 && (
        <div className="px-5 py-2.5 bg-amber-500/5 border-b border-amber-500/20 text-[11px] text-amber-300/90 flex items-center gap-2">
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
          <span>
            LIVE mode: if these positions don&apos;t match your Hyperliquid wallet, click <strong>Reconcile w/ HL</strong> to force-close ghost entries.
          </span>
        </div>
      )}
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
