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
    <div data-testid={TEST_IDS.alertsPanel} className="bg-[#121212] border border-[#27272A]">
      <div className="px-5 py-4 border-b border-[#27272A] flex items-center justify-between">
        <div className="font-heading text-lg">Alerts</div>
        <div className="text-xs text-zinc-500 font-mono uppercase tracking-widest">Live</div>
      </div>
      <div className="max-h-[360px] overflow-y-auto">
        {(!alerts || alerts.length === 0) && (
          <div className="px-5 py-10 text-center text-zinc-500 text-sm">No alerts yet.</div>
        )}
        {alerts?.map((a) => (
          <div key={a.id} className={`px-5 py-3 border-l-2 border-b border-b-[#27272A]/50 ${toneMap[a.level] || toneMap.info}`}>
            <div className="text-xs font-mono text-zinc-500">{time(a.timestamp)}</div>
            <div className="text-sm mt-0.5">{a.message}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
