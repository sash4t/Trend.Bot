import React from "react";
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from "recharts";
import { TEST_IDS } from "@/constants/testIds";

export default function EquityChart({ points }) {
  const data = (points || []).map((p) => ({
    t: new Date(p.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    equity: p.equity_usdc,
    reserve: p.reserve_usdc,
  }));

  return (
    <div data-testid={TEST_IDS.equityChart} className="bg-[#121212] border border-[#27272A] p-5">
      <div className="flex items-center justify-between mb-4">
        <div className="font-heading text-lg">Equity Curve</div>
        <div className="text-xs text-zinc-500 font-mono uppercase tracking-widest">USDC</div>
      </div>
      <div className="h-64">
        {data.length < 2 ? (
          <div className="h-full flex items-center justify-center text-zinc-500 text-sm">
            Collecting data... equity is recorded every 5s while the bot runs.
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
