import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "@/lib/apiClient";
import { useAuth } from "@/contexts/AuthContext";

export default function AuthCallback() {
  const nav = useNavigate();
  const hasProcessed = useRef(false);
  const { setUser } = useAuth();
  const [err, setErr] = useState("");

  useEffect(() => {
    if (hasProcessed.current) return;
    hasProcessed.current = true;

    const hash = window.location.hash || "";
    const m = hash.match(/session_id=([^&]+)/);
    if (!m) { nav("/login", { replace: true }); return; }
    const sessionId = decodeURIComponent(m[1]);

    (async () => {
      try {
        const { data } = await api.post("/auth/session", { session_id: sessionId });
        if (data.session_token) localStorage.setItem("session_token", data.session_token);
        setUser(data.user);
        // clean the URL fragment
        window.history.replaceState({}, document.title, "/dashboard");
        nav("/dashboard", { replace: true, state: { user: data.user } });
      } catch (e) {
        setErr("Session exchange failed. Please try again.");
        setTimeout(() => nav("/login", { replace: true }), 2000);
      }
    })();
  }, [nav, setUser]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#0A0A0A]">
      <div className="text-center">
        <div className="font-heading text-2xl neon-text">Authenticating</div>
        <div className="mt-2 text-zinc-500 text-sm">{err || "Establishing session..."}</div>
      </div>
    </div>
  );
}
