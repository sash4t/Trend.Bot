import React from "react";
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from "recharts";
import { TEST_IDS } from "@/constants/testIds";

export default function EquityChart({ points }) {
  const data = (points || []).map((p) => ({
    t: new Date(p.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    equity: p.equity_usdc,
  }));

  const first = data[0]?.equity;
  const last = data[data.length - 1]?.equity;
  const delta = first != null && last != null ? last - first : 0;
  const deltaPct = first ? (delta / first) * 100 : 0;
  const up = delta >= 0;

  return (
    <div data-testid={TEST_IDS.equityChart} className="card p-5 h-full">
      <div className="flex items-center justify-between mb-4">
        <div className="font-heading text-lg">Equity Curve</div>
        {data.length >= 2 && (
          <div className={`text-xs font-mono ${up ? "text-emerald-400" : "text-red-400"}`}>
            {up ? "▲" : "▼"} {up ? "+" : ""}{delta.toFixed(2)} ({deltaPct.toFixed(2)}%)
          </div>
        )}
      </div>
      <div className="h-64">
        {data.length < 2 ? (
          <div className="h-full flex flex-col items-center justify-center text-zinc-600 text-sm gap-1">
            <div className="font-mono text-xs uppercase tracking-widest">— no signal —</div>
            <div className="text-xs">Equity samples every 5s while the bot runs.</div>
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="cyan-gradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#00F0FF" stopOpacity={0.35} />
                  <stop offset="100%" stopColor="#00F0FF" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="#27272A" vertical={false} strokeDasharray="2 4" />
              <XAxis dataKey="t" stroke="#52525B" tick={{ fill: "#52525B", fontSize: 10, fontFamily: "JetBrains Mono" }} />
              <YAxis stroke="#52525B" tick={{ fill: "#52525B", fontSize: 10, fontFamily: "JetBrains Mono" }}
                     domain={["auto", "auto"]} tickFormatter={(v) => v.toFixed(0)} />
              <Tooltip contentStyle={{ background: "#121212", border: "1px solid #27272A", borderRadius: 0, fontFamily: "JetBrains Mono", fontSize: 12 }}
                       labelStyle={{ color: "#A1A1AA" }} />
              <Area type="monotone" dataKey="equity" stroke="#00F0FF" strokeWidth={1.5} fill="url(#cyan-gradient)" />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
