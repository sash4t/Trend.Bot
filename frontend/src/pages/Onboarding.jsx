import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import Header from "@/components/Header";
import api from "@/lib/apiClient";
import { TEST_IDS } from "@/constants/testIds";
import { toast } from "sonner";
import WalletBalance from "@/components/WalletBalance";

function HLPairsHint({ network }) {
  const [pairs, setPairs] = useState(null);
  useEffect(() => {
    let cancel = false;
    api.get(`/hl/pairs?network=${network}`)
       .then(({ data }) => { if (!cancel) setPairs(data.pairs || []); })
       .catch(() => { if (!cancel) setPairs([]); });
    return () => { cancel = true; };
  }, [network]);
  if (pairs == null) return null;
  const preview = pairs.slice(0, 40);
  return (
    <div className="bg-[#121212] border border-[#27272A] p-6 text-sm text-zinc-400">
      <div className="flex items-center justify-between mb-2">
        <div className="font-heading text-white">Live Hyperliquid spot pairs</div>
        <div className="text-xs text-zinc-500 font-mono uppercase tracking-widest">
          {pairs.length} listed on {network}
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {preview.map((p) => (
          <span key={p} className="text-xs px-2 py-1 border border-[#27272A] font-mono text-zinc-300">{p}</span>
        ))}
        {pairs.length > preview.length && (
          <span className="text-xs px-2 py-1 text-zinc-500 font-mono">+{pairs.length - preview.length} more</span>
        )}
      </div>
      <div className="mt-3 text-xs text-zinc-500">
        Use these base symbols in the "scanned pairs" field on the Configuration page.
      </div>
    </div>
  );
}


export default function Onboarding() {
  const nav = useNavigate();
  const [summary, setSummary] = useState(null);
  const [status, setStatus] = useState(null);
  const [address, setAddress] = useState("");
  const [key, setKey] = useState("");
  const [network, setNetwork] = useState("mainnet");
  const [allocation, setAllocation] = useState(1000);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      const [c, s] = await Promise.all([
        api.get("/hl/credentials"),
        api.get("/dashboard/summary"),
      ]);
      setStatus(c.data); setSummary(s.data); setAllocation(s.data.allocated_usdc);
      if (c.data.credentials?.main_address) setAddress(c.data.credentials.main_address);
      if (c.data.credentials?.network) setNetwork(c.data.credentials.network);
    } catch (err) { console.error("onboarding load failed", err); }
  };
  useEffect(() => { load(); /* eslint-disable-next-line react-hooks/exhaustive-deps -- mount-only fetch */ }, []);

  const save = async () => {
    if (!address || !key) { toast.error("Provide main wallet address & agent private key"); return; }
    setBusy(true);
    try {
      await api.post("/hl/credentials", { main_address: address, agent_private_key: key, network });
      await api.put("/bot/config", { allocated_usdc: Number(allocation) });
      toast.success("Hyperliquid connected & allocation saved");
      setKey("");
      load();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to save credentials");
    } finally { setBusy(false); }
  };

  const disconnect = async () => {
    if (!window.confirm("Disconnect Hyperliquid credentials? Live trading will be disabled.")) return;
    try {
      await api.delete("/hl/credentials");
      toast.success("Disconnected");
      load();
    } catch { toast.error("Failed to disconnect"); }
  };

  return (
    <div className="min-h-screen bg-[#0A0A0A]">
      <Header summary={summary} refresh={load} />
      <main className="max-w-3xl mx-auto p-6 space-y-6">
        <div>
          <h1 className="font-heading text-3xl md:text-4xl">Connect Hyperliquid</h1>
          <p className="text-zinc-500 text-sm mt-2 leading-relaxed">
            Generate an <span className="neon-text">Agent Wallet</span> from the Hyperliquid app (More → API → Generate API Wallet).
            The agent key is stored <em>encrypted</em> server-side; your main wallet key is never required or transmitted.
          </p>
        </div>

        <div className="bg-[#121212] border border-[#27272A] p-6 space-y-4">
          <div>
            <label className="text-zinc-400 text-xs uppercase tracking-widest font-mono block mb-1">Main Wallet Address</label>
            <input data-testid={TEST_IDS.onboardingAddress} value={address} onChange={(e) => setAddress(e.target.value)}
                   placeholder="0x..."
                   className="w-full bg-[#0A0A0A] border border-[#27272A] focus:border-[#00F0FF] px-3 py-2 font-mono text-sm outline-none" />
          </div>
          <div>
            <label className="text-zinc-400 text-xs uppercase tracking-widest font-mono block mb-1">Agent Private Key</label>
            <input data-testid={TEST_IDS.onboardingAgentKey} type="password" value={key} onChange={(e) => setKey(e.target.value)}
                   placeholder="0x... (never leaves the server unencrypted)"
                   className="w-full bg-[#0A0A0A] border border-[#27272A] focus:border-[#00F0FF] px-3 py-2 font-mono text-sm outline-none" />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-zinc-400 text-xs uppercase tracking-widest font-mono block mb-1">Network</label>
              <select data-testid={TEST_IDS.onboardingNetwork} value={network} onChange={(e) => setNetwork(e.target.value)}
                      className="w-full bg-[#0A0A0A] border border-[#27272A] focus:border-[#00F0FF] px-3 py-2 font-mono text-sm outline-none">
                <option value="mainnet">Mainnet</option>
                <option value="testnet">Testnet</option>
              </select>
            </div>
            <div>
              <label className="text-zinc-400 text-xs uppercase tracking-widest font-mono block mb-1">USDC Allocation</label>
              <input data-testid={TEST_IDS.onboardingAllocation} type="number" min={10} value={allocation}
                     onChange={(e) => setAllocation(e.target.value)}
                     className="w-full bg-[#0A0A0A] border border-[#27272A] focus:border-[#00F0FF] px-3 py-2 font-mono text-sm outline-none" />
            </div>
          </div>
          <div className="flex items-center gap-3 pt-2">
            <button data-testid={TEST_IDS.onboardingSave} onClick={save} disabled={busy}
                    className="bg-[#00F0FF] text-black font-medium px-6 py-2 hover:bg-[#00D0DD] uppercase tracking-widest text-xs">
              {busy ? "Saving..." : "Save & Verify"}
            </button>
            {status?.connected && (
              <button onClick={disconnect} className="text-xs text-red-400 hover:text-red-300 uppercase tracking-widest">
                Disconnect
              </button>
            )}
            <div className="ml-auto text-xs font-mono">
              Status: {status?.connected
                ? <span className="text-emerald-400">CONNECTED · {status.credentials?.network?.toUpperCase()}</span>
                : <span className="text-zinc-500">NOT CONNECTED</span>}
            </div>
          </div>
        </div>

        <div className="bg-[#121212] border border-[#27272A] p-6 text-sm text-zinc-400 leading-relaxed">
          <div className="font-heading text-white mb-2">Safety guarantees</div>
          <ul className="space-y-1 text-xs list-disc pl-5">
            <li>Spot only. No leverage. No margin.</li>
            <li>The bot only touches your allocated USDC. Nothing outside is ever deployed.</li>
            <li>Mandatory stop-loss on every entry. No averaging-down.</li>
            <li>Holding USDC in reserve is an expected, valid state.</li>
            <li>Kill switch liquidates all positions to USDC within seconds.</li>
          </ul>
        </div>

        <WalletBalance variant="card" />

        <HLPairsHint network={network} />

        <div className="flex gap-3">
          <button onClick={() => nav("/configuration")}
                  className="border border-[#27272A] hover:border-[#00F0FF] text-white px-6 py-2 uppercase tracking-widest text-xs">
            Continue to Configuration →
          </button>
        </div>
      </main>
    </div>
  );
}
