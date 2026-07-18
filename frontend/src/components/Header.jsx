import React, { useEffect, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { AlertTriangle, Power, Pause, Play, Menu, X } from "lucide-react";
import api from "@/lib/apiClient";
import { TEST_IDS } from "@/constants/testIds";
import { useAuth } from "@/contexts/AuthContext";
import { toast } from "sonner";
import WalletBalance from "@/components/WalletBalance";

const linkBase = "px-3 py-2 text-xs uppercase tracking-widest font-mono transition-colors";
const linkActive = "text-[#00F0FF] border-b-2 border-[#00F0FF]";
const linkIdle = "text-zinc-400 hover:text-white border-b-2 border-transparent";

export default function Header({ summary, refresh }) {
  const nav = useNavigate();
  const { user, logout } = useAuth();
  const [busy, setBusy] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const mode = summary?.mode || "paper";
  const running = summary?.running;

  const toggleMode = async () => {
    setBusy(true);
    try {
      const nextMode = mode === "paper" ? "live" : "paper";
      await api.put("/bot/config", { mode: nextMode });
      toast.success(`Mode set to ${nextMode.toUpperCase()}`);
      refresh?.();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to switch mode");
    } finally { setBusy(false); }
  };

  const kill = async () => {
    if (!window.confirm("KILL SWITCH: Sell all positions to USDC & pause the bot?")) return;
    setBusy(true);
    try {
      const { data } = await api.post("/bot/kill-switch");
      toast.success(`Kill switch: closed ${data.closed} position(s)`);
      refresh?.();
    } catch (e) { toast.error(e.response?.data?.detail || "Kill switch failed"); }
    finally { setBusy(false); }
  };

  const start = async () => {
    setBusy(true);
    try { await api.post("/bot/start"); toast.success("Bot started"); refresh?.(); }
    catch (e) { toast.error(e.response?.data?.detail || "Failed to start"); }
    finally { setBusy(false); }
  };
  const pause = async () => {
    setBusy(true);
    try { await api.post("/bot/pause"); toast.success("Bot paused"); refresh?.(); }
    catch (e) { toast.error("Failed to pause"); }
    finally { setBusy(false); }
  };

  const doLogout = async () => { await logout(); nav("/login", { replace: true }); };

  return (
    <header className="bg-[#0A0A0A] border-b border-[#27272A] sticky top-0 z-40">
      <div className="max-w-[1500px] mx-auto px-4 md:px-6 flex items-center gap-2 md:gap-4 h-16">
        <div className="font-heading text-xl font-medium">Trend<span className="neon-text">.</span>Bot</div>
        <div className="hidden md:flex items-center ml-6">
          <NavLink data-testid={TEST_IDS.navDashboard} to="/dashboard" className={({isActive}) => `${linkBase} ${isActive ? linkActive : linkIdle}`}>Dashboard</NavLink>
          <NavLink data-testid={TEST_IDS.navConfig} to="/configuration" className={({isActive}) => `${linkBase} ${isActive ? linkActive : linkIdle}`}>Configuration</NavLink>
          <NavLink data-testid={TEST_IDS.navOnboarding} to="/onboarding" className={({isActive}) => `${linkBase} ${isActive ? linkActive : linkIdle}`}>Connect</NavLink>
          <NavLink data-testid={TEST_IDS.navBacktest} to="/backtest" className={({isActive}) => `${linkBase} ${isActive ? linkActive : linkIdle}`}>Backtest</NavLink>
        </div>
        <div className="ml-auto flex items-center gap-3">
          <WalletBalance variant="compact" />
          <button
            data-testid={TEST_IDS.modeToggle}
            onClick={toggleMode} disabled={busy}
            className={`text-xs px-3 py-1.5 border font-mono uppercase tracking-widest transition-colors ${
              mode === "live"
                ? "border-red-500 text-red-400 hover:bg-red-500/10"
                : "border-[#27272A] text-zinc-300 hover:border-[#00F0FF] hover:text-[#00F0FF]"
            }`}
          >
            {mode === "live" ? "● LIVE" : "○ PAPER"}
          </button>
          {running ? (
            <button data-testid={TEST_IDS.pauseBotBtn} onClick={pause} disabled={busy}
                    className="text-xs px-3 py-1.5 border border-[#27272A] text-zinc-300 hover:border-[#00F0FF] flex items-center gap-1 font-mono uppercase">
              <Pause className="w-3 h-3" /> Pause
            </button>
          ) : (
            <button data-testid={TEST_IDS.startBotBtn} onClick={start} disabled={busy}
                    className="text-xs px-3 py-1.5 bg-[#00F0FF] text-black font-medium flex items-center gap-1 font-mono uppercase hover:bg-[#00D0DD]">
              <Play className="w-3 h-3" /> Start
            </button>
          )}
          <button data-testid={TEST_IDS.killSwitchBtn} onClick={kill} disabled={busy}
                  className="text-xs px-3 md:px-4 py-1.5 bg-red-500 text-white font-bold uppercase tracking-widest hover:bg-red-600 flex items-center gap-1">
            <Power className="w-3 h-3" /> <span className="hidden sm:inline">Kill Switch</span><span className="sm:hidden">Kill</span>
          </button>
          <div className="hidden md:flex items-center gap-2 pl-3 border-l border-[#27272A]">
            {user?.picture && <img src={user.picture} alt="" className="w-7 h-7 rounded-full border border-[#27272A]" />}
            <button data-testid={TEST_IDS.logoutBtn} onClick={doLogout} className="text-xs text-zinc-500 hover:text-white uppercase tracking-wider">Logout</button>
          </div>
          <button onClick={() => setMobileOpen(v => !v)} className="md:hidden p-1.5 border border-[#27272A] text-zinc-300" aria-label="Toggle menu">
            {mobileOpen ? <X className="w-4 h-4"/> : <Menu className="w-4 h-4"/>}
          </button>
        </div>
      </div>
      {mobileOpen && (
        <div className="md:hidden border-t border-[#27272A] bg-[#0A0A0A]">
          <NavLink onClick={() => setMobileOpen(false)} data-testid={TEST_IDS.navDashboard} to="/dashboard" className={({isActive}) => `block px-6 py-3 text-xs uppercase tracking-widest font-mono ${isActive ? "text-[#00F0FF]" : "text-zinc-300"}`}>Dashboard</NavLink>
          <NavLink onClick={() => setMobileOpen(false)} data-testid={TEST_IDS.navConfig} to="/configuration" className={({isActive}) => `block px-6 py-3 text-xs uppercase tracking-widest font-mono ${isActive ? "text-[#00F0FF]" : "text-zinc-300"}`}>Configuration</NavLink>
          <NavLink onClick={() => setMobileOpen(false)} data-testid={TEST_IDS.navOnboarding} to="/onboarding" className={({isActive}) => `block px-6 py-3 text-xs uppercase tracking-widest font-mono ${isActive ? "text-[#00F0FF]" : "text-zinc-300"}`}>Connect</NavLink>
          <NavLink onClick={() => setMobileOpen(false)} data-testid={TEST_IDS.navBacktest} to="/backtest" className={({isActive}) => `block px-6 py-3 text-xs uppercase tracking-widest font-mono ${isActive ? "text-[#00F0FF]" : "text-zinc-300"}`}>Backtest</NavLink>
          <button data-testid={TEST_IDS.logoutBtn} onClick={doLogout} className="block w-full text-left px-6 py-3 text-xs text-zinc-500 uppercase tracking-wider border-t border-[#27272A]">Logout</button>
        </div>
      )}
    </header>
  );
}
