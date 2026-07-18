import React, { useState } from "react";
import { RotateCcw } from "lucide-react";
import api from "@/lib/apiClient";
import { toast } from "sonner";
import { TEST_IDS } from "@/constants/testIds";

const num = (v, d = 2) => (v ?? 0).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });

export function StatCard({ label, value, sub, tone = "default", action, accent = false }) {
  const toneCls =
    tone === "success" ? "text-emerald-400" :
    tone === "danger"  ? "text-red-400" :
    tone === "cyan"    ? "neon-text" : "text-white";
  return (
    <div className={`card ${accent ? "card-hl" : ""} p-5 relative`}>
      <div className="flex items-start justify-between gap-2">
        <div className="text-[10px] uppercase tracking-[0.18em] text-zinc-500 font-mono">{label}</div>
        {action}
      </div>
      <div className={`mt-3 text-2xl md:text-[26px] font-mono tracking-tight ${toneCls}`}>{value}</div>
      {sub && <div className="mt-1.5 text-[11px] text-zinc-500 font-mono">{sub}</div>}
    </div>
  );
}

export default function PnLCard({ summary, refresh }) {
  const [resetting, setResetting] = useState(false);
  if (!summary) return null;
  const total = (summary.realized_pnl || 0) + (summary.unrealized_pnl || 0);
  const totalPct = summary.initial_balance ? (total / summary.initial_balance) * 100 : 0;
  const tone = total >= 0 ? "success" : "danger";

  const resetRealized = async () => {
    if (!window.confirm(
      "Reset Realized PnL to 0?\n\n" +
      "Archives closed positions (kept in trade log) and clears the equity curve. Open positions untouched."
    )) return;
    setResetting(true);
    try {
      const { data } = await api.post("/dashboard/reset-realized-pnl");
      toast.success(`Realized PnL reset · ${data.archived} position(s) archived`);
      refresh?.();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to reset");
    } finally { setResetting(false); }
  };

  return (
    <div data-testid={TEST_IDS.pnlCard} className="grid grid-cols-2 md:grid-cols-4 gap-3 md:gap-4">
      <StatCard
        accent
        label="Equity"
        value={`${num(summary.equity_usdc)}`}
        sub={`Allocated ${num(summary.allocated_usdc)}`}
        tone="cyan"
      />
      <StatCard
        label="Reserve"
        value={`${num(summary.reserve_usdc)}`}
        sub={`Deployed ${num(summary.deployed_usdc)}`}
      />
      <StatCard
        label="Unrealized"
        value={`${summary.unrealized_pnl >= 0 ? "+" : ""}${num(summary.unrealized_pnl)}`}
        tone={summary.unrealized_pnl >= 0 ? "success" : "danger"}
      />
      <StatCard
        label="Realized"
        value={`${summary.realized_pnl >= 0 ? "+" : ""}${num(summary.realized_pnl)}`}
        sub={`Total ${total >= 0 ? "+" : ""}${num(total)} (${totalPct.toFixed(2)}%)`}
        tone={tone}
        action={
          <button
            data-testid="reset-realized-pnl-btn"
            onClick={resetRealized}
            disabled={resetting}
            className="text-zinc-600 hover:text-[#00F0FF] transition-colors disabled:opacity-30"
            title="Reset Realized PnL"
            aria-label="Reset realized PnL"
          >
            <RotateCcw className={`w-3.5 h-3.5 ${resetting ? "animate-spin" : ""}`} />
          </button>
        }
      />
    </div>
  );
}
