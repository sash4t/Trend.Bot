import React, { useEffect, useState } from "react";
import Header from "@/components/Header";
import api from "@/lib/apiClient";
import { TEST_IDS } from "@/constants/testIds";
import { toast } from "sonner";

const Metric = ({ label, value, tone }) => (
  <div className="bg-[#0A0A0A] border border-[#27272A] p-4">
    <div className="text-xs uppercase tracking-widest text-zinc-500 font-mono">{label}</div>
    <div className={`mt-2 text-xl font-mono ${tone || "text-white"}`}>{value}</div>
  </div>
);

export default function Backtest() {
  const [cfg, setCfg] = useState(null);
  const [symbol, setSymbol] = useState("BTC");
  const [days, setDays] = useState(30);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [summary, setSummary] = useState(null);

  useEffect(() => {
    api.get("/bot/config").then(({ data }) => {
      setCfg(data);
      if (data.scanned_pairs?.length) setSymbol(data.scanned_pairs[0]);
    });
    api.get("/dashboard/summary").then(({ data }) => setSummary(data));
  }, []);

  const run = async () => {
    setBusy(true); setResult(null);
    try {
      const { data } = await api.post("/backtest", { symbol, days: Number(days) });
      setResult(data);
    } catch (e) { toast.error("Backtest failed"); }
    finally { setBusy(false); }
  };

  return (
    <div className="min-h-screen bg-[#0A0A0A]">
      <Header summary={summary} />
      <main className="max-w-5xl mx-auto p-6 space-y-6">
        <div>
          <h1 className="font-heading text-3xl md:text-4xl">Backtest</h1>
          <p className="text-zinc-500 text-sm mt-2">
            Runs your current strategy configuration against synthetic historical hourly candles. Drawdown and losing streaks are shown as prominently as return. Past behaviour of a simulator is not a promise of future returns.
          </p>
        </div>

        <div className="bg-[#121212] border border-[#27272A] p-6 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="text-zinc-400 text-xs uppercase tracking-widest font-mono block mb-1">Symbol</label>
              <select data-testid={TEST_IDS.backtestSymbol} value={symbol} onChange={(e) => setSymbol(e.target.value)}
                      className="w-full bg-[#0A0A0A] border border-[#27272A] focus:border-[#00F0FF] px-3 py-2 font-mono text-sm outline-none">
                {(cfg?.scanned_pairs || ["BTC", "ETH", "SOL", "HYPE", "PURR"]).map((s) => (
                  <option key={s} value={s}>{s}/USDC</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-zinc-400 text-xs uppercase tracking-widest font-mono block mb-1">Days</label>
              <input data-testid={TEST_IDS.backtestDays} type="number" min={7} max={180} value={days}
                     onChange={(e) => setDays(e.target.value)}
                     className="w-full bg-[#0A0A0A] border border-[#27272A] focus:border-[#00F0FF] px-3 py-2 font-mono text-sm outline-none" />
            </div>
            <div className="flex items-end">
              <button data-testid={TEST_IDS.backtestRun} onClick={run} disabled={busy}
                      className="bg-[#00F0FF] text-black font-medium px-6 py-2 hover:bg-[#00D0DD] uppercase tracking-widest text-xs w-full md:w-auto">
                {busy ? "Running..." : "Run Backtest"}
              </button>
            </div>
          </div>
        </div>

        {result && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <Metric label="Trades" value={result.trades} />
              <Metric label="Final Equity" value={`${result.end_equity.toLocaleString()} USDC`} tone={result.total_pnl >= 0 ? "text-emerald-400" : "text-red-400"} />
              <Metric label="Max Drawdown" value={`${result.max_drawdown_pct.toFixed(2)}%`} tone="text-red-400" />
              <Metric label="Max Losing Streak" value={result.max_losing_streak} tone="text-red-400" />
            </div>
            <div className="bg-[#121212] border border-[#27272A]">
              <div className="px-5 py-4 border-b border-[#27272A] font-heading">Trade details (last 50)</div>
              <div className="overflow-x-auto max-h-[400px] overflow-y-auto">
                <table className="w-full text-sm font-mono">
                  <thead className="sticky top-0 bg-[#121212]">
                    <tr className="text-zinc-500 text-xs uppercase tracking-wider">
                      <th className="text-left px-5 py-2 font-normal">#</th>
                      <th className="text-right px-3 py-2 font-normal">Entry</th>
                      <th className="text-right px-3 py-2 font-normal">Exit</th>
                      <th className="text-left px-3 py-2 font-normal">Reason</th>
                      <th className="text-right px-5 py-2 font-normal">PnL</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.trade_details.map((t, i) => {
                      // Trade backtest results have no server-side id; build a stable
                      // composite key from immutable fields (entry+exit+reason+index).
                      const key = `${t.entry}-${t.exit}-${t.reason}-${i}`;
                      return (
                        <tr key={key} className="border-t border-[#27272A]/50">
                          <td className="px-5 py-2 text-zinc-500">{i + 1}</td>
                          <td className="px-3 py-2 text-right text-zinc-400">{t.entry.toFixed(4)}</td>
                          <td className="px-3 py-2 text-right text-zinc-400">{t.exit.toFixed(4)}</td>
                          <td className="px-3 py-2 text-zinc-400">{t.reason}</td>
                          <td className={`px-5 py-2 text-right ${t.pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                            {t.pnl >= 0 ? "+" : ""}{t.pnl.toFixed(2)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
