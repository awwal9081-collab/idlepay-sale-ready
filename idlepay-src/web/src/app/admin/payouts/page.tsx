"use client";
import { useCallback, useEffect, useState } from "react";
import RequireAuth from "@/components/RequireAuth";
import { ApiError } from "@/lib/api";
import { bff } from "@/lib/backend";
import { useAuth } from "@/lib/auth-context";
import { usdCents } from "@/lib/money";

type AdminPayout = { id: string; user_id: string | null; method: string; destination_hint: string; gross_cents: number; fee_cents: number;
  net_cents: number; status: string; review_reasons: string[]; created_at: string };

function Queue() {
  const { role } = useAuth();
  const [rows, setRows] = useState<AdminPayout[] | null>(null);
  const [error, setError] = useState(""); const [reason, setReason] = useState<Record<string, string>>({}); const [busy, setBusy] = useState("");

  const load = useCallback(async () => {
    try { setRows(await bff<AdminPayout[]>("admin/payouts?status=pending_review")); setError(""); }
    catch (e) { setError(e instanceof ApiError ? e.message : "Couldn’t load payouts."); setRows([]); }
  }, []);
  useEffect(() => { if (role === "admin") load(); }, [role, load]);

  async function act(id: string, action: "approve" | "reject") {
    if (action === "reject" && (reason[id] ?? "").trim().length < 3) return setError("Give a reason (at least 3 characters) to reject.");
    setBusy(id); setError("");
    try { await bff(`admin/payouts/${id}/${action}`, { method: "POST", body: action === "reject" ? { reason: reason[id].trim() } : undefined }); await load(); }
    catch (e) { setError(e instanceof ApiError ? e.message : "Action failed."); }
    finally { setBusy(""); }
  }
  if (role !== "admin") return <p className="card" role="alert">Administrator access is required.</p>;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-extrabold">Payouts awaiting review</h1>
      <p className="muted">Approving does not send money; sending is disabled until a payout provider is configured. You can’t review your own payouts.</p>
      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
      {rows === null ? <p className="muted" role="status">Loading…</p> : rows.length === 0 ? <p className="card muted">Nothing is waiting for review.</p> : rows.map((p) => (
        <section key={p.id} className="card space-y-2">
          <p className="font-semibold">{usdCents(p.gross_cents)} gross · fee {usdCents(p.fee_cents)} · pays {usdCents(p.net_cents)} via {p.method} ({p.destination_hint})</p>
          <p className="muted">User {p.user_id} · requested {new Date(p.created_at).toLocaleString()} · {p.review_reasons.length ? `flags: ${p.review_reasons.join(", ")}` : "no flags"}</p>
          <label htmlFor={`r-${p.id}`} className="sr-only">Reason for rejecting</label>
          <input id={`r-${p.id}`} className="field" placeholder="Reason (required to reject)" value={reason[p.id] ?? ""} onChange={(e) => setReason({ ...reason, [p.id]: e.target.value })} />
          <div className="flex gap-3">
            <button className="btn" disabled={busy === p.id} onClick={() => act(p.id, "approve")}>Approve</button>
            <button className="btn btn-o" disabled={busy === p.id} onClick={() => act(p.id, "reject")}>Reject</button>
          </div>
        </section>))}
    </div>
  );
}
export default function Page() { return <RequireAuth><Queue /></RequireAuth>; }
