"use client";
import { useEffect, useState } from "react";
import RequireAuth from "@/components/RequireAuth";
import { ApiError } from "@/lib/api";
import { DAILY_MAX_GB, RATE_MICROS_PER_GB, earningsMode, service, useEarnings, usd, usdCents } from "@/lib/earnings";
import { useAuth } from "@/lib/auth-context";

function Dashboard() {
  const s = useEarnings(); const { email } = useAuth();
  const [agree, setAgree] = useState(false); const [busy, setBusy] = useState(false); const [error, setError] = useState("");
  useEffect(() => service.start(), []);
  const backend = earningsMode === "backend";
  const pct = Math.min(100, (s.usedTodayGb / Math.max(s.capGb, 1)) * 100);

  async function run(action: () => Promise<void>) {
    setError(""); setBusy(true);
    try { await action(); } catch (e) { setError(e instanceof ApiError || e instanceof Error ? e.message : "Something went wrong."); }
    finally { setBusy(false); }
  }
  if (!s.ready) return <p className="muted" role="status">Loading…</p>;

  return (
    <div className="space-y-4">
      {s.error && <p className="card text-sm text-red-700 dark:text-red-400" role="alert">{s.error}</p>}
      <section className="rounded-2xl bg-emerald-700 p-6 text-white dark:bg-emerald-600" aria-label="Balance">
        <p className="text-sm opacity-90">Balance available{email ? ` · ${email}` : ""}</p>
        <p className="text-5xl font-extrabold tabular-nums md:text-7xl">{usd(s.balanceMicros, 4)}</p>
        <p className="text-sm opacity-90">{s.sharing ? (s.usedTodayGb >= s.capGb ? "Daily cap reached. Sharing resumes tomorrow." : "Sharing is on · $0.10 per GB") : "Sharing is off"}</p>
      </section>
      <section className="card space-y-3">
        {backend && !s.sharing ? (
          <>
            <h2 className="text-lg font-bold">Turn on sharing</h2>
            <p className="muted">Your balance only grows when the Idlepay client app, working with our partners, reports data it shared for you. Turning this on records your consent.</p>
            <label className="flex gap-2 text-sm"><input type="checkbox" className="mt-1" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
              <span>I consent to sharing idle bandwidth as described on the <a className="underline" href="/transparency">Transparency page</a> (policy v{s.policyVersion}). I can withdraw consent any time.</span></label>
            <button className="btn" disabled={!agree || busy} onClick={() => run(() => service.setSharing(true))}>{busy ? <><span className="spin" />Saving…</> : "Turn on sharing"}</button>
          </>
        ) : (
          <>
            <label className="flex items-center gap-3 font-semibold"><input type="checkbox" className="h-5 w-5 accent-emerald-700" checked={s.sharing} disabled={busy}
              onChange={(e) => run(() => service.setSharing(e.target.checked))} /> {backend ? "Sharing consent is on (untick to withdraw)" : "Share idle bandwidth"}</label>
            {!backend && <p className="muted">Demo toggle only: this page can’t share bandwidth. Real sharing needs the consent-gated client app.</p>}
          </>
        )}
        <label htmlFor="cap" className="text-sm font-medium">Daily cap (GB), {DAILY_MAX_GB} GB = $10/day maximum</label>
        <select id="cap" className="field max-w-xs" value={s.capGb} disabled={busy} onChange={(e) => run(() => service.setCap(+e.target.value))}>
          {[5, 10, 50, 100].map((g) => <option key={g} value={g}>{g}</option>)}
        </select>
        {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
      </section>
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="card"><p className="muted">Data shared</p><p className="text-2xl font-bold tabular-nums">{s.sharedGb.toFixed(3)} GB</p></div>
        <div className="card"><p className="muted">Your rate</p><p className="text-2xl font-bold">{usd(RATE_MICROS_PER_GB)} / GB</p></div>
        <div className="card"><p className="muted">Today’s cap used</p><p className="text-2xl font-bold">{Math.round(pct)}%</p>
          <div className="mt-2 h-2.5 overflow-hidden rounded bg-slate-200 dark:bg-slate-700"><div className="h-full bg-blue-600" style={{ width: `${pct}%` }} /></div></div>
      </div>
      <section className="card overflow-x-auto"><h2 className="mb-2 text-lg font-bold">Payout history</h2>
        {s.payouts.length === 0 ? <p className="muted">No payouts yet. Withdraw once you reach $5.</p> : (
          <table className="w-full text-sm"><thead><tr className="text-left text-slate-600 dark:text-slate-400"><th>Date</th><th>Method</th><th>You receive</th><th>Fee</th><th>Status</th></tr></thead>
            <tbody>{s.payouts.map((p) => <tr key={p.id} className="border-t border-slate-200 dark:border-slate-700"><td className="py-2">{p.date}</td><td>{p.method}</td><td>{usdCents(p.grossCents - p.feeCents)}</td><td>{usdCents(p.feeCents)}</td><td>{p.status}</td></tr>)}</tbody></table>)}
      </section>
    </div>
  );
}
export default function Page() { return <RequireAuth><Dashboard /></RequireAuth>; }
