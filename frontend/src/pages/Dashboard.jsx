import React, { useCallback, useEffect, useState } from "react";
import Header from "@/components/Header";
import PnLCard from "@/components/PnLCard";
import HoldingsPanel from "@/components/HoldingsPanel";
import EquityChart from "@/components/EquityChart";
import TradeLog from "@/components/TradeLog";
import StrategySignals from "@/components/StrategySignals";
import AlertsPanel from "@/components/AlertsPanel";
import TrendingPanel from "@/components/TrendingPanel";
import TopupWidget from "@/components/TopupWidget";
import WalletBalance from "@/components/WalletBalance";
import api from "@/lib/apiClient";

export default function Dashboard() {
  const [summary, setSummary] = useState(null);
  const [equity, setEquity] = useState([]);
  const [trades, setTrades] = useState([]);
  const [signals, setSignals] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [cfg, setCfg] = useState(null);

  const load = useCallback(async () => {
    try {
      const [s, e, t, sg, al, c] = await Promise.all([
        api.get("/dashboard/summary"),
        api.get("/dashboard/equity"),
        api.get("/dashboard/trades"),
        api.get("/dashboard/signals"),
        api.get("/dashboard/alerts"),
        api.get("/bot/config"),
      ]);
      setSummary(s.data); setEquity(e.data); setTrades(t.data); setSignals(sg.data); setAlerts(al.data); setCfg(c.data);
    } catch (err) { console.error("dashboard load failed", err); }
  }, []);

  useEffect(() => {
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, [load]);

  return (
    <div className="min-h-screen bg-[#0A0A0A]">
      <Header summary={summary} refresh={load} />
      <main className="max-w-[1500px] mx-auto p-4 md:p-6 space-y-4 md:space-y-6">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-3">
          <div>
            <h1 className="font-heading text-3xl md:text-4xl font-medium tracking-tight">Terminal</h1>
            <p className="text-zinc-500 text-sm mt-1 font-mono uppercase tracking-widest">
              {summary?.mode?.toUpperCase() || "PAPER"} MODE ·
              <span className={summary?.running ? "text-[#00F0FF]" : "text-zinc-500"}>
                {" "}{summary?.running ? "RUNNING" : "PAUSED"}
              </span>
              {" · PULSE 5s"}
            </p>
          </div>
          <div className="text-xs text-zinc-500 font-mono">
            Scanning: {(summary?.holdings?.length ?? 0)} open positions · Reserve {(summary?.reserve_usdc ?? 0).toLocaleString()} USDC
          </div>
        </div>

        <PnLCard summary={summary} refresh={load} />

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2"><EquityChart points={equity} /></div>
          <div className="space-y-6">
            <WalletBalance variant="card" />
            <TopupWidget summary={summary} refresh={load} />
            <StrategySignals signals={signals} />
          </div>
        </div>

        <HoldingsPanel summary={summary} refresh={load} />

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2"><TradeLog trades={trades} /></div>
          <TrendingPanel scannedPairs={cfg?.scanned_pairs || []} onAdded={load} />
        </div>

        <AlertsPanel alerts={alerts} />

        <div className="text-xs text-zinc-600 text-center py-4 uppercase tracking-widest font-mono">
          Spot only · No leverage · No return promises · You control every risk parameter
        </div>
      </main>
    </div>
  );
}
