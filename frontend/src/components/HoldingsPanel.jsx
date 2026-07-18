import React, { useState } from "react";
import { AlertTriangle, RefreshCcw } from "lucide-react";
import api from "@/lib/apiClient";
import { toast } from "sonner";
import { TEST_IDS } from "@/constants/testIds";
import HoldingRow from "@/components/HoldingRow";

export default function HoldingsPanel({ summary, refresh }) {
  const holdings = summary?.holdings || [];
  const [closingId, setClosingId] = useState(null);
  const [reconciling, setReconciling] = useState(false);
  const isLive = summary?.mode === "live";

  const closeOne = async (h, force = false) => {
    if (!force) {
      const pnl = h.unrealized_pnl ?? 0;
      const sign = pnl >= 0 ? "+" : "";
      const conf =
        `Close ${h.symbol} at market?\n\n` +
        `Qty: ${h.qty}\nMark: ${h.current_price} USDC\n` +
        `Est. PnL: ${sign}${pnl.toFixed(2)} USDC`;
      if (!window.confirm(conf)) return;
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
    if (!isLive) { toast.info("Reconcile only applies in LIVE mode."); return; }
    if (!window.confirm(
      "Reconcile open positions with Hyperliquid?\n\n" +
      "This checks your real HL wallet balance for each open position. Any position " +
      "that isn't actually held on HL (ghost positions) will be force-closed in the app."
    )) return;
    setReconciling(true);
    try {
      const { data } = await api.post("/positions/reconcile", { auto_close: true });
      if (data.closed > 0) toast.success(`Reconciled: ${data.closed} ghost position(s) force-closed`);
      else if (data.checked === 0) toast.info("No open positions to reconcile");
      else toast.success(`All ${data.checked} position(s) match Hyperliquid balances`);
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
            {holdings.map((h) => (
              <HoldingRow key={h.id} holding={h} busy={closingId === h.id} onClose={closeOne} />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
