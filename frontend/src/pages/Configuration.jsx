import React, { useEffect, useState } from "react";
import Header from "@/components/Header";
import api from "@/lib/apiClient";
import { TEST_IDS } from "@/constants/testIds";
import { toast } from "sonner";
import { Check } from "lucide-react";

function PresetCards({ presets, active, onApply, disabled }) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
      {presets.map((p) => {
        const isActive = active === p.key;
        return (
          <button
            key={p.key}
            data-testid={`preset-${p.key}-btn`}
            onClick={() => onApply(p.key)}
            disabled={disabled}
            className={`text-left p-5 border transition-all ${
              isActive
                ? "border-[#00F0FF] bg-[#00F0FF]/5 neon-border"
                : "border-[#27272A] bg-[#121212] hover:border-[#00F0FF]/50"
            }`}
          >
            <div className="flex items-center justify-between">
              <div className="font-heading text-lg text-white">{p.label}</div>
              {isActive && <Check className="w-4 h-4 text-[#00F0FF]" />}
            </div>
            <div className="text-xs text-zinc-400 mt-2 leading-relaxed">{p.tagline}</div>
            <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-xs font-mono text-zinc-500">
              <span>Pos {p.fields.max_position_pct}%</span>
              <span>SL {p.fields.stop_loss_pct}%</span>
              <span>TP {p.fields.take_profit_pct}%</span>
              <span>EMA {p.fields.ema_fast}/{p.fields.ema_slow}</span>
              <span>RSI &gt;{p.fields.rsi_threshold}</span>
              <span>Slots {p.fields.max_concurrent_positions}</span>
            </div>
          </button>
        );
      })}
    </div>
  );
}

const Row = ({ label, hint, children }) => (
  <div className="grid grid-cols-1 md:grid-cols-5 gap-3 items-center border-b border-[#27272A]/50 py-3">
    <div className="md:col-span-2">
      <div className="text-sm text-white">{label}</div>
      {hint && <div className="text-xs text-zinc-500 mt-0.5">{hint}</div>}
    </div>
    <div className="md:col-span-3">{children}</div>
  </div>
);

const NumInput = ({ value, onChange, step = 1, min, max, testId }) => (
  <input data-testid={testId} type="number" value={value ?? ""} step={step} min={min} max={max}
         onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
         className="bg-[#0A0A0A] border border-[#27272A] focus:border-[#00F0FF] px-3 py-2 font-mono text-sm outline-none w-40" />
);

export default function Configuration() {
  const [cfg, setCfg] = useState(null);
  const [summary, setSummary] = useState(null);
  const [presets, setPresets] = useState([]);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const [c, s, p] = await Promise.all([
      api.get("/bot/config"),
      api.get("/dashboard/summary"),
      api.get("/bot/presets"),
    ]);
    setCfg(c.data); setSummary(s.data); setPresets(p.data);
  };
  useEffect(() => { load(); /* eslint-disable-next-line react-hooks/exhaustive-deps -- mount-only fetch */ }, []);

  if (!cfg) return null;

  // When a user edits any field manually, we clear active_preset so the highlight is honest
  const set = (k, v) => setCfg((prev) => ({ ...prev, [k]: v, active_preset: null }));

  const applyPreset = async (key) => {
    setBusy(true);
    try {
      const { data } = await api.post("/bot/preset", { key });
      setCfg(data.config);
      toast.success(`${presets.find((p) => p.key === key)?.label} preset applied`);
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to apply preset");
    } finally { setBusy(false); }
  };

  const save = async () => {
    setBusy(true);
    try {
      const payload = { ...cfg };
      delete payload.user_id; delete payload.updated_at; delete payload.running;
      const { data } = await api.put("/bot/config", payload);
      setCfg(data);
      toast.success("Configuration saved");
      load();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Save failed");
    } finally { setBusy(false); }
  };

  return (
    <div className="min-h-screen bg-[#0A0A0A]">
      <Header summary={summary} refresh={load} />
      <main className="max-w-5xl mx-auto p-6 space-y-6">
        <div>
          <h1 className="font-heading text-3xl md:text-4xl">Configuration</h1>
          <p className="text-zinc-500 text-sm mt-2">
            Pick a preset to load a full strategy bundle, or tune each parameter individually.
            Changes to risk limits are blocked while positions are open — pause or use the kill switch first.
          </p>
        </div>

        <div className="space-y-2">
          <div className="text-xs uppercase tracking-widest text-zinc-500 font-mono">Strategy Presets</div>
          <PresetCards presets={presets} active={cfg.active_preset} onApply={applyPreset} disabled={busy} />
        </div>

        <div className="bg-[#121212] border border-[#27272A] p-6">
          <div className="font-heading text-lg mb-2">Capital & Risk</div>
          <Row label="Allocated USDC budget" hint="Total bot budget. Bot will never touch USDC outside this pool.">
            <NumInput value={cfg.allocated_usdc} onChange={(v) => set("allocated_usdc", v)} min={10} />
          </Row>
          <Row label="Max position size (% of allocation)" hint="Per-trade sizing cap.">
            <NumInput value={cfg.max_position_pct} onChange={(v) => set("max_position_pct", v)} min={1} max={100} />
          </Row>
          <Row label="Max concurrent positions" hint="Avoid over-diversifying into dust.">
            <NumInput value={cfg.max_concurrent_positions} onChange={(v) => set("max_concurrent_positions", v)} min={1} max={10} />
          </Row>
          <Row label="Max deployed at once (%)" hint="Cap on total USDC deployed. Reserve is held as USDC.">
            <NumInput value={cfg.max_deployed_pct} onChange={(v) => set("max_deployed_pct", v)} min={10} max={100} />
          </Row>
          <Row label="Stop-loss (%) — mandatory" hint="Applied to every entry. Cannot be disabled.">
            <NumInput value={cfg.stop_loss_pct} onChange={(v) => set("stop_loss_pct", v)} step={0.1} min={0.5} max={50} />
          </Row>
          <Row label="Take-profit (%) — optional" hint="Leave empty to disable.">
            <NumInput value={cfg.take_profit_pct} onChange={(v) => set("take_profit_pct", v)} step={0.1} min={0.5} max={200} />
          </Row>
          <Row label="Trailing stop (%) — optional" hint="Trails highest post-entry price.">
            <NumInput value={cfg.trailing_stop_pct} onChange={(v) => set("trailing_stop_pct", v)} step={0.1} min={0.5} max={50} />
          </Row>
          <Row label="Time-based flat exit (hours)" hint="Close if flat/unprofitable this long.">
            <NumInput value={cfg.time_exit_hours} onChange={(v) => set("time_exit_hours", v)} min={1} />
          </Row>
          <Row
            label="Min 24h volume filter (USDC)"
            hint="Skip pairs with less than this daily HL volume. Prevents rejected orders on thin books. 0 = disabled. Try 1000000 (1M USDC) for majors-only."
          >
            <NumInput
              value={cfg.min_24h_volume_usdc}
              onChange={(v) => set("min_24h_volume_usdc", v)}
              step={100000}
              min={0}
              testId="cfg-min-24h-volume"
            />
          </Row>
        </div>

        <div className="bg-[#121212] border border-[#27272A] p-6">
          <div className="font-heading text-lg mb-2">Strategy Signals</div>
          <Row label="EMA fast period"><NumInput value={cfg.ema_fast} onChange={(v) => set("ema_fast", v)} min={3} max={100} /></Row>
          <Row label="EMA slow period"><NumInput value={cfg.ema_slow} onChange={(v) => set("ema_slow", v)} min={5} max={300} /></Row>
          <Row label="RSI period"><NumInput value={cfg.rsi_period} onChange={(v) => set("rsi_period", v)} min={3} max={100} /></Row>
          <Row label="RSI momentum threshold"><NumInput value={cfg.rsi_threshold} onChange={(v) => set("rsi_threshold", v)} step={1} min={40} max={80} /></Row>
          <Row label="ATR period"><NumInput value={cfg.atr_period} onChange={(v) => set("atr_period", v)} min={5} max={50} /></Row>
          <Row label="ATR minimum (%) — volatility gate" hint="Skip flat/choppy markets.">
            <NumInput value={cfg.atr_min} onChange={(v) => set("atr_min", v)} step={0.1} min={0} max={20} />
          </Row>
          <Row label="Scanned pairs" hint="Fixed: every USDC-quoted spot pair on Hyperliquid is scanned every pulse.">
            <div className="text-xs font-mono text-[#00F0FF] uppercase tracking-widest">ALL HL SPOT PAIRS</div>
          </Row>
        </div>

        <div className="flex items-center gap-3">
          <button data-testid={TEST_IDS.configSave} onClick={save} disabled={busy}
                  className="bg-[#00F0FF] text-black font-medium px-6 py-2 hover:bg-[#00D0DD] uppercase tracking-widest text-xs">
            {busy ? "Saving..." : "Save Configuration"}
          </button>
          <div className="text-xs text-zinc-500 font-mono">
            Two independent signals + volatility gate required for every entry
          </div>
        </div>
      </main>
    </div>
  );
}
