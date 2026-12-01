"use client";

import React, { useState } from "react";
import { AuthSession, login } from "@/lib/trustwiseApi";

interface LoginViewProps {
  onSuccess: (session: AuthSession) => void;
}

export default function LoginView({ onSuccess }: LoginViewProps) {
  const [trustCode, setTrustCode] = useState("SEVA-001");
  const [email, setEmail] = useState("admin@sevatrust.org");
  const [password, setPassword] = useState("Admin@123");
  const [rememberMe, setRememberMe] = useState(true);
  const [showHelp, setShowHelp] = useState(false);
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
    <div
      className="relative flex min-h-screen flex-col justify-between overflow-hidden px-6 py-7 text-white select-none"
      style={{
        background: "linear-gradient(180deg, #f59e0b 0%, #f97316 38%, #f43f5e 78%, #e11d48 100%)",
      }}
    >
      {/* Subtle Background Skyline Bars */}
      <div className="pointer-events-none absolute inset-x-0 bottom-20 flex items-end justify-center gap-3 opacity-15">
        {[90, 150, 120, 210, 175, 250, 140, 220, 270, 190, 240, 160, 210, 130, 180, 110].map((h, i) => (
          <div
            key={i}
            className="w-7 rounded-t-full bg-rose-900"
            style={{ height: `${h}px` }}
          />
        ))}
      </div>

      {/* Top Left Brand Title */}
      <header className="relative z-10 mx-auto w-full max-w-7xl">
        <div className="text-lg font-extrabold tracking-widest text-white drop-shadow-xs sm:text-xl">
          TRUSTWISE ERP DASHBOARD
        </div>
      </header>

      {/* Center Coral Login Card */}
      <main className="relative z-20 mx-auto my-6 w-full max-w-[430px]">
        <div
          className="rounded-2xl px-5 py-7 shadow-[0_24px_60px_rgba(159,18,57,0.38)] sm:px-8 sm:py-9"
          style={{ backgroundColor: "#f42553" }}
        >
          {error && (
            <div className="mb-4 rounded-lg border border-white/40 bg-rose-950/30 px-3.5 py-2 text-xs font-medium text-white">
              {error}
            </div>
          )}

          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
            <div>
              <input
                required
                value={trustCode}
                onChange={(e) => setTrustCode(e.target.value)}
                placeholder="Trust Code (e.g. SEVA-001)"
                className="w-full rounded-lg border border-white/75 bg-white/10 px-4 py-2.5 text-sm font-medium text-white placeholder-white/75 outline-none transition focus:border-white focus:bg-white/15"
              />
            </div>

            <div>
              <input
                required
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="admin@trustwise.org"
                className="w-full rounded-lg border border-white/75 bg-white/10 px-4 py-2.5 text-sm font-medium text-white placeholder-white/75 outline-none transition focus:border-white focus:bg-white/15"
              />
            </div>

            <div>
              <input
                required
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Secret key..."
                className="w-full rounded-lg border border-white/75 bg-white/10 px-4 py-2.5 text-sm font-medium text-white placeholder-white/75 outline-none transition focus:border-white focus:bg-white/15"
              />
            </div>

            <div className="flex items-center justify-between pt-1">
              <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-white/95">
                <input
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  className="h-4 w-4 rounded border-none accent-amber-400"
                />
                Remember me
              </label>

              <button
                type="submit"
                disabled={loading}
                className="rounded-lg border border-white/80 bg-gradient-to-r from-amber-500 to-orange-500 px-6 py-2 text-xs font-bold tracking-wide text-white shadow-md transition hover:brightness-110 disabled:opacity-60"
              >
                {loading ? "Signing in..." : "Let me in"}
              </button>
            </div>
          </form>

          <div className="mt-5">
            <button
              type="button"
              onClick={() => setShowHelp((v) => !v)}
              className="text-[11px] font-medium text-white/85 underline-offset-2 hover:text-white hover:underline"
            >
              Help! I can&apos;t remember my password
            </button>
            {showHelp && (
              <div className="mt-2 rounded-lg bg-black/20 px-3 py-2 font-mono text-[11px] text-white/95">
                Demo Admin &mdash; Trust: <strong>SEVA-001</strong> &middot; Email: <strong>admin@sevatrust.org</strong>{" "}
                &middot; Key: <strong>Admin@123</strong>
              </div>
            )}
          </div>
        </div>
      </main>

      {/* Bottom Giant TRUSTWISE Wordmark + Vector Illustration */}
      <footer className="relative z-10 mx-auto flex w-full max-w-6xl flex-col items-center">
        <div className="relative flex w-full items-end justify-center pt-2">
          {/* Decorative SVG Icons & Collaborating Figures */}
          <svg
            viewBox="0 0 960 220"
            className="w-full max-w-5xl drop-shadow-sm"
            aria-label="TrustWise ERP Illustration"
          >
            {/* Ground shadow */}
            <ellipse cx="480" cy="198" rx="410" ry="12" fill="rgba(136, 19, 55, 0.35)" />

            {/* Coin stack & Rupee/Dollar badge left */}
            <g transform="translate(225, 22)">
              <rect x="0" y="56" width="44" height="10" rx="4" fill="#fbbf24" />
              <rect x="0" y="44" width="44" height="10" rx="4" fill="#f59e0b" />
              <rect x="0" y="32" width="44" height="10" rx="4" fill="#fbbf24" />
              <circle cx="22" cy="14" r="18" fill="#fb7185" stroke="#fff" strokeWidth="2.5" />
              <text x="22" y="20" textAnchor="middle" fill="#fff" fontSize="18" fontWeight="800">
                ₹
              </text>
            </g>

            {/* Lightbulb */}
            <g transform="translate(390, 28)">
              <circle cx="24" cy="24" r="22" fill="#fcd34d" opacity="0.9" />
              <path d="M16 42h16v6H16z" fill="#fff" />
              <path d="M24 14v18M18 20c0-4 12-4 12 0" stroke="#92400e" strokeWidth="2" fill="none" />
            </g>

            {/* Pie Chart Right */}
            <g transform="translate(650, 26)">
              <circle cx="34" cy="34" r="30" fill="#fb7185" />
              <path d="M34 34 L34 4 A30 30 0 0 1 62 24 Z" fill="#fde047" />
              <circle cx="34" cy="34" r="13" fill="#f43f5e" />
            </g>

            {/* Giant TRUSTWISE Wordmark */}
            <text
              x="480"
              y="185"
              textAnchor="middle"
              fill="#ffffff"
              fontSize="118"
              fontWeight="900"
              letterSpacing="4"
              style={{ fontFamily: "Inter, system-ui, sans-serif" }}
            >
              TRUSTWISE
            </text>

            {/* Stylized Collaborating Figures */}
            {/* Person 1 left holding chart */}
            <g transform="translate(105, 118)">
              <circle cx="18" cy="10" r="7" fill="#1e293b" />
              <path d="M10 20 h16 l4 26 h-24 z" fill="#fde047" />
              <rect x="10" y="46" width="6" height="32" fill="#0f172a" />
              <rect x="20" y="46" width="6" height="32" fill="#0f172a" />
            </g>

            {/* Person 2 sitting on T */}
            <g transform="translate(168, 72)">
              <circle cx="14" cy="8" r="6.5" fill="#1e293b" />
              <path d="M6 16 h16 l2 18 h-18 z" fill="#10b981" />
              <path d="M10 34 l16 14" stroke="#0f172a" strokeWidth="5" strokeLinecap="round" />
            </g>

            {/* Person 3 & 4 holding key near center */}
            <g transform="translate(350, 122)">
              <circle cx="16" cy="8" r="6.5" fill="#1e293b" />
              <path d="M8 16 h16 l2 26 h-20 z" fill="#facc15" />
              <rect x="9" y="42" width="5.5" height="30" fill="#0f172a" />
              <rect x="18" y="42" width="5.5" height="30" fill="#0f172a" />
            </g>
            <g transform="translate(425, 122)">
              <circle cx="16" cy="8" r="6.5" fill="#1e293b" />
              <path d="M8 16 h16 l2 26 h-20 z" fill="#a3e635" />
              <rect x="9" y="42" width="5.5" height="30" fill="#0f172a" />
              <rect x="18" y="42" width="5.5" height="30" fill="#0f172a" />
            </g>

            {/* Person 5 & 6 right */}
            <g transform="translate(675, 65)">
              <circle cx="14" cy="8" r="6.5" fill="#1e293b" />
              <path d="M6 16 h16 l2 20 h-18 z" fill="#fef3c7" />
              <path d="M14 36 l8 22" stroke="#0f172a" strokeWidth="5" strokeLinecap="round" />
            </g>
            <g transform="translate(815, 118)">
              <circle cx="16" cy="8" r="6.5" fill="#1e293b" />
              <path d="M8 16 h16 l3 26 h-22 z" fill="#38bdf8" />
              <rect x="9" y="42" width="5.5" height="30" fill="#0f172a" />
              <rect x="18" y="42" width="5.5" height="30" fill="#0f172a" />
            </g>
          </svg>
        </div>
      </footer>
    </div>
  );
}
