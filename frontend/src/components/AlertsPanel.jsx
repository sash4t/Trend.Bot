import React from "react";
import { TEST_IDS } from "@/constants/testIds";

const toneMap = {
  info: "text-zinc-300 border-l-zinc-500",
  success: "text-emerald-300 border-l-emerald-500",
  warning: "text-amber-300 border-l-amber-500",
  danger: "text-red-300 border-l-red-500",
};
const time = (ts) => new Date(ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });

export default function AlertsPanel({ alerts }) {
  return (
    <div data-testid={TEST_IDS.alertsPanel} className="card">
      <div className="px-5 py-4 border-b border-[#27272A] flex items-center justify-between">
        <div className="font-heading text-lg">Alerts</div>
        <div className="flex items-center gap-2 text-[10px] font-mono uppercase tracking-[0.18em] text-zinc-500">
          <span className="live-dot" style={{ width: 6, height: 6 }}></span> Live
        </div>
      </div>
      <div className="max-h-[420px] overflow-y-auto">
        {(!alerts || alerts.length === 0) && (
          <div className="px-5 py-10 text-center text-zinc-600 text-xs font-mono uppercase tracking-widest">— all quiet —</div>
        )}
        {alerts?.map((a) => (
          <div key={a.id} className={`px-5 py-3 border-l-2 border-b border-b-[#27272A]/50 ${toneMap[a.level] || toneMap.info}`}>
            <div className="text-[10px] font-mono text-zinc-500 uppercase tracking-widest">{time(a.timestamp)}</div>
            <div className="text-sm mt-0.5">{a.message}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
