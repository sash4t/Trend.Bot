import React from "react";
import { TEST_IDS } from "@/constants/testIds";

const num = (v, d = 2) => (v ?? 0).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });

export function StatCard({ label, value, sub, tone = "default" }) {
  const toneCls = tone === "success" ? "text-emerald-400" : tone === "danger" ? "text-red-400" : tone === "cyan" ? "neon-text" : "text-white";
  return (
    <div className="bg-[#121212] border border-[#27272A] p-5">
      <div className="text-xs uppercase tracking-widest text-zinc-500 font-mono">{label}</div>
      <div className={`mt-3 text-2xl font-mono tracking-tight ${toneCls}`}>{value}</div>
      {sub && <div className="mt-1 text-xs text-zinc-500 font-mono">{sub}</div>}
    </div>
  );
}

export default function PnLCard({ summary }) {
  if (!summary) return null;
  const total = (summary.realized_pnl || 0) + (summary.unrealized_pnl || 0);
  const totalPct = summary.initial_balance ? (total / summary.initial_balance) * 100 : 0;
  const tone = total >= 0 ? "success" : "danger";
  return (
    <div data-testid={TEST_IDS.pnlCard} className="grid grid-cols-2 md:grid-cols-4 gap-4">
      <StatCard label="Equity" value={`${num(summary.equity_usdc)} USDC`} sub={`Alloc: ${num(summary.allocated_usdc)} USDC`} tone="cyan" />
      <StatCard label="Reserve" value={`${num(summary.reserve_usdc)} USDC`} sub={`Deployed: ${num(summary.deployed_usdc)} USDC`} />
      <StatCard label="Unrealized PnL" value={`${summary.unrealized_pnl >= 0 ? "+" : ""}${num(summary.unrealized_pnl)} USDC`} tone={summary.unrealized_pnl >= 0 ? "success" : "danger"} />
      <StatCard label="Realized PnL" value={`${summary.realized_pnl >= 0 ? "+" : ""}${num(summary.realized_pnl)} USDC`}
                sub={`Total: ${total >= 0 ? "+" : ""}${num(total)} (${totalPct.toFixed(2)}%)`}
                tone={tone} />
    </div>
  );
}
