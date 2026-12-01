"use client";

import React, { useEffect, useState } from "react";
import LoginView from "@/components/LoginView";
import TrustErpShell from "@/components/TrustErpShell";
import { AuthSession, fetchMe } from "@/lib/trustwiseApi";

const SESSION_KEY = "trustwise_session_token";

export default function HomePage() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    const saved = typeof window !== "undefined" ? window.localStorage.getItem(SESSION_KEY) : null;
    if (!saved) {
      setChecking(false);
      return;
    }
    fetchMe(saved)
      .then((s) => setSession(s))
      .catch(() => window.localStorage.removeItem(SESSION_KEY))
      .finally(() => setChecking(false));
  }, []);

  function handleLoginSuccess(s: AuthSession) {
    window.localStorage.setItem(SESSION_KEY, s.token);
    setSession(s);
  }

  function handleLogout() {
    window.localStorage.removeItem(SESSION_KEY);
    setSession(null);
  }

  if (checking) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm font-medium text-slate-500">
        Loading TrustWise...
      </div>
    );
  }

  if (!session) {
    return <LoginView onSuccess={handleLoginSuccess} />;
  }

  return <TrustErpShell session={session} onLogout={handleLogout} />;
}
