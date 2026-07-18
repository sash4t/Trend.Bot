import React, { useState } from "react";
import api from "@/lib/apiClient";
import { toast } from "sonner";
import { Plus } from "lucide-react";

export default function TopupWidget({ summary, refresh }) {
  const [amt, setAmt] = useState(100);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    const n = Number(amt);
    if (!n || n <= 0) { toast.error("Enter a positive USDC amount"); return; }
    setBusy(true);
    try {
      const { data } = await api.post("/bot/topup", { amount_usdc: n });
      toast.success(`+${n} USDC · Allocation ${data.allocated_usdc.toFixed(2)}`);
      setAmt(100);
      refresh?.();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Top-up failed");
    } finally { setBusy(false); }
  };

  return (
    <div data-testid="topup-widget" className="card p-5">
      <div className="flex items-center justify-between mb-3">
        <div className="font-heading text-lg flex items-center gap-2">
          <Plus className="w-4 h-4 text-[#00F0FF]" /> Top-up
        </div>
        <div className="text-[10px] text-zinc-500 font-mono uppercase tracking-[0.18em]">
          Alloc {(summary?.allocated_usdc ?? 0).toFixed(0)}
        </div>
      </div>
      <div className="flex items-center gap-2">
        <input
          data-testid="topup-amount-input"
          type="number"
          min={1}
          value={amt}
          onChange={(e) => setAmt(e.target.value)}
          className="flex-1 bg-[#0A0A0A] border border-[#27272A] focus:border-[#00F0FF] px-3 py-2 font-mono text-sm outline-none"
        />
        <button
          data-testid="topup-submit-btn"
          onClick={submit}
          disabled={busy}
          className="bg-[#00F0FF] text-black font-medium px-4 py-2 hover:bg-[#00D0DD] uppercase tracking-widest text-xs disabled:opacity-40"
        >
          {busy ? "…" : "Add"}
        </button>
      </div>
    </div>
  );
}
