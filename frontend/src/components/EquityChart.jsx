import React from "react";
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from "recharts";
import { TEST_IDS } from "@/constants/testIds";

// Stable references — extracted from JSX to avoid new-object-per-render.
const CHART_MARGIN = { top: 10, right: 10, left: 0, bottom: 0 };
const AXIS_TICK = { fill: "#52525B", fontSize: 10, fontFamily: "JetBrains Mono" };
const TOOLTIP_CONTENT_STYLE = {
  background: "#121212",
  border: "1px solid #27272A",
  borderRadius: 0,
  fontFamily: "JetBrains Mono",
  fontSize: 12,
};
const TOOLTIP_LABEL_STYLE = { color: "#A1A1AA" };
const Y_DOMAIN = ["auto", "auto"];
const yTickFormatter = (v) => v.toFixed(0);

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
            <AreaChart data={data} margin={CHART_MARGIN}>
              <defs>
                <linearGradient id="cyan-gradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#00F0FF" stopOpacity={0.35} />
                  <stop offset="100%" stopColor="#00F0FF" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="#27272A" vertical={false} strokeDasharray="2 4" />
              <XAxis dataKey="t" stroke="#52525B" tick={AXIS_TICK} />
              <YAxis stroke="#52525B" tick={AXIS_TICK} domain={Y_DOMAIN} tickFormatter={yTickFormatter} />
              <Tooltip contentStyle={TOOLTIP_CONTENT_STYLE} labelStyle={TOOLTIP_LABEL_STYLE} />
              <Area type="monotone" dataKey="equity" stroke="#00F0FF" strokeWidth={1.5} fill="url(#cyan-gradient)" />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
