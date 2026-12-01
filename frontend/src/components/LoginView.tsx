"use client";

import React, { useState } from "react";
import { Building2, KeyRound, Lock, Mail, ShieldCheck } from "lucide-react";
import { AuthSession, login } from "@/lib/trustwiseApi";

interface LoginViewProps {
  onSuccess: (session: AuthSession) => void;
}

export default function LoginView({ onSuccess }: LoginViewProps) {
  const [trustCode, setTrustCode] = useState("SEVA-001");
  const [email, setEmail] = useState("admin@sevatrust.org");
  const [password, setPassword] = useState("Admin@123");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const session = await login(trustCode, email, password);
      onSuccess(session);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to sign in");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Left Brand Panel */}
      <div className="hidden w-5/12 flex-col justify-between bg-slate-900 p-12 text-white lg:flex">
        <div>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-lg">
              <Building2 className="h-5 w-5" />
            </div>
            <span className="text-xl font-bold tracking-tight">TrustWise</span>
          </div>
          <h1 className="mt-12 text-3xl font-bold leading-tight tracking-tight text-white">
            Unified Governance &amp; Operations for Charitable Trusts
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-300">
            Manage trust documents, vendor bills, inventory, statutory compliance (12A, 80G, FCRA, Form 10B), and
            role-based team accountability in one workspace.
          </p>
        </div>

        <div className="space-y-4 border-t border-slate-800 pt-6 text-xs text-slate-400">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            <span>Private office-network document sharing with local workstation storage</span>
          </div>
          <div className="flex items-center gap-2.5">
            <KeyRound className="h-4 w-4 text-indigo-400" />
            <span>Full admin &amp; staff activity audit trail on every action</span>
          </div>
        </div>
      </div>

      {/* Right Login Form */}
      <div className="flex flex-1 items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
          <div className="mb-8">
            <div className="mb-3 flex items-center gap-2.5 lg:hidden">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
                <Building2 className="h-5 w-5" />
              </div>
              <span className="text-lg font-bold text-slate-900">TrustWise</span>
            </div>
            <h2 className="text-2xl font-bold tracking-tight text-slate-900">Sign in to your Trust</h2>
            <p className="mt-1 text-sm text-slate-500">Enter your Trust Code and account credentials</p>
          </div>

          {error && (
            <div className="mb-5 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {error}
            </div>
          )}

          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-600">
                Trust Code
              </label>
              <div className="relative">
                <Building2 className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  required
                  value={trustCode}
                  onChange={(e) => setTrustCode(e.target.value)}
                  placeholder="e.g. SEVA-001"
                  className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-10 pr-3 text-sm text-slate-900 outline-none focus:border-indigo-600 focus:ring-2 focus:ring-indigo-100"
                />
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-600">
                Email Address
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="admin@sevatrust.org"
                  className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-10 pr-3 text-sm text-slate-900 outline-none focus:border-indigo-600 focus:ring-2 focus:ring-indigo-100"
                />
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-600">
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  required
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-10 pr-3 text-sm text-slate-900 outline-none focus:border-indigo-600 focus:ring-2 focus:ring-indigo-100"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="mt-2 w-full rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-50"
            >
              {loading ? "Signing in..." : "Sign In"}
            </button>
          </form>

          <div className="mt-6 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-600">
            <div className="font-semibold text-slate-800">Default Trust Admin Credentials</div>
            <div className="mt-1 font-mono text-[11px] text-slate-600">
              Trust: SEVA-001 &middot; Email: admin@sevatrust.org &middot; Pass: Admin@123
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
