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

function StatusStrip({ summary }) {
  const mode = summary?.mode?.toUpperCase() || "PAPER";
  const running = !!summary?.running;
  const openCount = summary?.holdings?.length ?? 0;
  const maxConcurrent = summary?.max_concurrent ?? 0;
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs font-mono uppercase tracking-widest text-zinc-500">
      <div className="flex items-center gap-2">
        <span className={`live-dot ${running ? "" : "paused"}`}></span>
        <span className={running ? "text-white" : "text-zinc-400"}>{running ? "Running" : "Paused"}</span>
      </div>
      <div className="flex items-center gap-1.5">
        <span className="text-zinc-600">Mode</span>
        <span className={mode === "LIVE" ? "text-red-400" : "text-zinc-300"}>{mode}</span>
      </div>
      <div className="flex items-center gap-1.5">
        <span className="text-zinc-600">Pulse</span>
        <span className="text-zinc-300">5s</span>
      </div>
      <div className="flex items-center gap-1.5">
        <span className="text-zinc-600">Positions</span>
        <span className="text-zinc-300">{openCount}/{maxConcurrent || "—"}</span>
      </div>
    </div>
  );
}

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
      <main className="max-w-[1500px] mx-auto p-4 md:p-6 space-y-5 md:space-y-6 fade-in">
        {/* Title + status */}
        <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3">
          <div>
            <div className="flex items-baseline gap-3">
              <h1 className="font-heading text-3xl md:text-4xl font-medium tracking-tight">Terminal</h1>
              <span className="hidden md:inline text-xs text-zinc-600 font-mono uppercase tracking-widest">
                / {summary?.mode?.toUpperCase() || "PAPER"}
              </span>
            </div>
          </div>
          <StatusStrip summary={summary} />
        </div>

        {/* KPIs */}
        <PnLCard summary={summary} refresh={load} />

        {/* Chart + side rail */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 md:gap-6">
          <div className="lg:col-span-2"><EquityChart points={equity} /></div>
          <div className="space-y-5 md:space-y-6">
            <WalletBalance variant="card" />
            <TopupWidget summary={summary} refresh={load} />
          </div>
        </div>

        {/* Open positions */}
        <HoldingsPanel summary={summary} refresh={load} />

        {/* Signals + Trending */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 md:gap-6">
          <div className="lg:col-span-2"><StrategySignals signals={signals} /></div>
          <TrendingPanel scannedPairs={cfg?.scanned_pairs || []} onAdded={load} />
        </div>

        {/* Trade log + Alerts */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 md:gap-6">
          <div className="lg:col-span-2"><TradeLog trades={trades} /></div>
          <AlertsPanel alerts={alerts} />
        </div>
      </main>
    </div>
  );
}
