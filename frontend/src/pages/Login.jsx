import React from "react";
import { TEST_IDS } from "@/constants/testIds";

export default function Login() {
  const handleLogin = () => {
    // REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
    const redirectUrl = window.location.origin + "/dashboard";
    window.location.href = `https://auth.emergentagent.com/?redirect=${encodeURIComponent(redirectUrl)}`;
  };

  return (
    <div data-testid={TEST_IDS.loginPage} className="min-h-screen bg-[#0A0A0A] bg-grid flex items-center justify-center px-6 relative overflow-hidden">
      <div className="absolute inset-0 pointer-events-none">
        <div className="absolute -top-40 -left-40 w-[500px] h-[500px] rounded-full blur-3xl opacity-20"
             style={{ background: "radial-gradient(circle, #00F0FF, transparent 60%)" }} />
        <div className="absolute -bottom-40 -right-40 w-[600px] h-[600px] rounded-full blur-3xl opacity-15"
             style={{ background: "radial-gradient(circle, #0066FF, transparent 60%)" }} />
      </div>

      <div className="relative z-10 max-w-md w-full">
        <div className="mb-10 text-center">
          <div className="inline-block px-3 py-1 border border-[#27272A] text-xs uppercase tracking-widest text-zinc-400 font-mono mb-6">
            v0.1 — Hyperliquid Spot
          </div>
          <h1 className="font-heading text-5xl md:text-6xl font-medium tracking-tight leading-none">
            Trend<span className="neon-text">.</span>Bot
          </h1>
          <p className="mt-4 text-zinc-400 text-sm md:text-base leading-relaxed">
            Automated trend-following on Hyperliquid spot markets. Signals, sizing,
            and risk controls in one terminal.
          </p>
        </div>

        <div className="bg-[#121212] border border-[#27272A] p-8">
          <div className="mb-6">
            <div className="text-zinc-400 text-xs uppercase tracking-wider mb-2">Sign in</div>
            <div className="text-lg">Continue with Google</div>
          </div>
          <button
            data-testid={TEST_IDS.googleLoginBtn}
            onClick={handleLogin}
            className="w-full bg-white text-black font-medium py-3 flex items-center justify-center gap-3 hover:bg-zinc-200 transition-colors"
          >
            <svg width="18" height="18" viewBox="0 0 24 24">
              <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
              <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
              <path fill="#FBBC05" d="M5.84 14.1c-.22-.66-.35-1.36-.35-2.1s.13-1.44.35-2.1V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.83z"/>
              <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.83C6.71 7.31 9.14 5.38 12 5.38z"/>
            </svg>
            Sign in with Google
          </button>
          <p className="mt-6 text-xs text-zinc-500 leading-relaxed">
            By continuing you consent to encrypted storage of your Hyperliquid agent-wallet
            credentials, used only to place orders within your configured risk limits.
            Spot-only. No leverage. No margin.
          </p>
        </div>

        <div className="mt-8 text-center text-xs text-zinc-600 font-mono uppercase tracking-widest">
          Precision · Transparency · Control
        </div>
      </div>
    </div>
  );
}
