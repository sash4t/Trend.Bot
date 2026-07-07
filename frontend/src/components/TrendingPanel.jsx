import React, { useEffect, useState } from "react";
import api from "@/lib/apiClient";
import { toast } from "sonner";
import { TrendingUp, TrendingDown, Plus } from "lucide-react";

export default function TrendingPanel({ scannedPairs, onAdded }) {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    try {
      const { data } = await api.get("/hl/trending?network=mainnet&top=15");
      setRows(data.trending || []);
    } catch (err) { console.error("trending fetch failed", err); }
    setLoading(false);
  };
  useEffect(() => {
    load();
    const id = setInterval(load, 30000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one-shot mount + interval; `load` is a closed-over local
  }, []);

  const add = async (sym) => {
    if (scannedPairs?.includes(sym)) { toast.info(`${sym} already in scanned pairs`); return; }
    try {
      const next = [...(scannedPairs || []), sym];
      await api.put("/bot/config", { scanned_pairs: next });
      toast.success(`Added ${sym} to scanned pairs`);
      onAdded?.(next);
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to add");
    }
  };

  return (
    <div data-testid="trending-panel" className="bg-[#121212] border border-[#27272A]">
      <div className="px-5 py-4 border-b border-[#27272A] flex items-center justify-between">
        <div className="font-heading text-lg">Trending on Hyperliquid</div>
        <div className="hidden sm:block text-xs text-zinc-500 font-mono uppercase tracking-widest">24H volume</div>
      </div>
      <div className="max-h-[360px] overflow-y-auto">
        {loading && rows.length === 0 && (
          <div className="px-5 py-10 text-center text-zinc-500 text-sm">Loading…</div>
        )}
        {rows.map((r) => {
          const scanned = scannedPairs?.includes(r.symbol);
          const up = r.change_24h_pct >= 0;
          return (
            <div key={r.symbol} className="px-5 py-2.5 border-b border-[#27272A]/40 flex items-center gap-3 hover:bg-[#1E1E1E]">
              <div className="w-20 text-sm text-white">{r.symbol}</div>
              <div className="w-24 text-right font-mono text-xs text-zinc-400">
                {r.price < 1 ? r.price.toFixed(6) : r.price.toFixed(4)}
              </div>
              <div className={`w-24 text-right font-mono text-xs flex items-center justify-end gap-1 ${up ? "text-emerald-400" : "text-red-400"}`}>
                {up ? <TrendingUp className="w-3 h-3"/> : <TrendingDown className="w-3 h-3"/>}
                {up ? "+" : ""}{r.change_24h_pct.toFixed(2)}%
              </div>
              <div className="flex-1 text-right font-mono text-xs text-zinc-500">
                ${(r.volume_24h_usdc / 1e6).toFixed(2)}M
              </div>
              <button
                data-testid={`trending-add-${r.symbol}-btn`}
                onClick={() => add(r.symbol)}
                disabled={scanned}
                title={scanned ? "Already scanned" : "Add to scanned pairs"}
                className={`p-1.5 border ${scanned ? "border-[#27272A] text-zinc-600 cursor-not-allowed" : "border-[#27272A] text-[#00F0FF] hover:border-[#00F0FF]"}`}
              >
                <Plus className="w-3 h-3" />
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}
