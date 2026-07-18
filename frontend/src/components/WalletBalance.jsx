import React, { useEffect, useState, useCallback } from "react";
import { Wallet, RefreshCw } from "lucide-react";
import api from "@/lib/apiClient";
import { TEST_IDS } from "@/constants/testIds";

const fmt = (v, d = 2) =>
  (v ?? 0).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });

const shortAddr = (a) => (a ? `${a.slice(0, 6)}…${a.slice(-4)}` : "");

/**
 * variant:
 *   - "compact": tight pill (Header). Shows USDC only.
 *   - "card":    full card (Onboarding & Dashboard PnL row). Shows USDC, total value, breakdown.
 */
export default function WalletBalance({ variant = "card", pollMs = 10000 }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/hl/balance");
      setData(data);
      setErr(null);
    } catch (e) {
      setErr(e.response?.data?.detail || "Failed to load wallet balance");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const id = setInterval(load, pollMs);
    return () => clearInterval(id);
  }, [load, pollMs]);

  if (variant === "compact") {
    if (!data?.connected) {
      return (
        <div
          data-testid={TEST_IDS.walletBalanceHeader}
          className="hidden lg:flex items-center gap-2 text-xs font-mono uppercase tracking-widest px-3 py-1.5 border border-[#27272A] text-zinc-500"
          title="Connect your Hyperliquid wallet to see balances"
        >
          <Wallet className="w-3 h-3" />
          <span>—</span>
        </div>
      );
    }
    return (
      <div
        data-testid={TEST_IDS.walletBalanceHeader}
        className="hidden lg:flex items-center gap-2 text-xs font-mono uppercase tracking-widest px-3 py-1.5 border border-[#27272A] text-zinc-300 hover:border-[#00F0FF] transition-colors"
        title={`Live Hyperliquid balance · ${shortAddr(data.main_address)} · ${data.network}`}
      >
        <Wallet className="w-3 h-3 neon-text" />
        <span className="text-zinc-500">Wallet</span>
        <span className="neon-text">{fmt(data.usdc)} USDC</span>
        {data.total_value_usdc > data.usdc + 0.01 && (
          <span className="text-zinc-500 normal-case">
            · ≈ {fmt(data.total_value_usdc)} total
          </span>
        )}
      </div>
    );
  }

  // card variant
  return (
    <div
      data-testid={TEST_IDS.walletBalance}
      className="bg-[#121212] border border-[#27272A] p-5"
    >
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <Wallet className="w-4 h-4 neon-text" />
          <div className="text-xs uppercase tracking-widest text-zinc-500 font-mono">
            Live Wallet Balance
          </div>
        </div>
        <button
          onClick={load}
          disabled={loading}
          className="text-zinc-500 hover:text-[#00F0FF] transition-colors"
          title="Refresh"
          aria-label="Refresh wallet balance"
        >
          <RefreshCw className={`w-3 h-3 ${loading ? "animate-spin" : ""}`} />
        </button>
      </div>

      {!data && err && (
        <div className="text-xs text-red-400 font-mono">{err}</div>
      )}

      {!data && !err && (
        <div className="text-xs text-zinc-500 font-mono">Loading…</div>
      )}

      {data && !data.connected && (
        <div className="text-xs text-zinc-500 font-mono leading-relaxed">
          Not connected. Add your Hyperliquid credentials on the <span className="neon-text">Connect</span> page
          to see your live wallet balance.
        </div>
      )}

      {data?.connected && (
        <>
          <div className="flex items-baseline gap-3">
            <div className="text-2xl font-mono tracking-tight neon-text">
              {fmt(data.usdc)} <span className="text-sm text-zinc-500">USDC</span>
            </div>
            {data.total_value_usdc > data.usdc + 0.01 && (
              <div className="text-xs font-mono text-zinc-500">
                ≈ {fmt(data.total_value_usdc)} total value
              </div>
            )}
          </div>
          <div className="mt-2 text-[10px] text-zinc-600 font-mono uppercase tracking-widest">
            {shortAddr(data.main_address)} · {data.network}
          </div>

          {data.balances?.length > 1 && (
            <div
              data-testid={TEST_IDS.walletBalanceDetails}
              className="mt-4 pt-4 border-t border-[#27272A] space-y-1.5 max-h-40 overflow-y-auto"
            >
              {data.balances.map((b) => (
                <div key={b.coin} className="flex items-center justify-between text-xs font-mono">
                  <span className="text-zinc-300">{b.coin}</span>
                  <span className="text-zinc-500">
                    {fmt(b.total, b.coin === "USDC" ? 2 : 4)}
                    {b.usdc_value > 0 && b.coin !== "USDC" && (
                      <span className="text-zinc-600"> · ≈ {fmt(b.usdc_value)} USDC</span>
                    )}
                  </span>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
