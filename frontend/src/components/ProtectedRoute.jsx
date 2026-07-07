import React, { useEffect, useState } from "react";
import { Navigate, useLocation } from "react-router-dom";
import api from "@/lib/apiClient";

export default function ProtectedRoute({ children }) {
  const location = useLocation();
  const [state, setState] = useState(location.state?.user ? "auth" : "checking");

  useEffect(() => {
    if (state === "auth") return;
    let cancelled = false;
    (async () => {
      try {
        await api.get("/auth/me");
        if (!cancelled) setState("auth");
      } catch {
        if (!cancelled) setState("no");
      }
    })();
    return () => { cancelled = true; };
  }, [state]);

  if (state === "checking") {
    return (
      <div className="min-h-screen flex items-center justify-center text-zinc-500 font-mono text-sm">
        Verifying session...
      </div>
    );
  }
  if (state === "no") return <Navigate to="/login" replace />;
  return children;
}
