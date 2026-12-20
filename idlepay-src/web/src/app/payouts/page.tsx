"use client";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import ApprovalOverlay from "@/components/ApprovalOverlay";
import RequireAuth from "@/components/RequireAuth";
import { ApiError } from "@/lib/api";
import { FEE_PERCENT, MIN_PAYOUT_CENTS, earningsMode, feeCents, mockEarnings, service, useEarnings, usdCents, type PayoutMethod } from "@/lib/earnings";

const METHODS: PayoutMethod[] = ["PayPal", "Bank transfer", "USDC"];
const PLACEHOLDER: Record<PayoutMethod, string> = { PayPal: "you@example.com", "Bank transfer": "IBAN, or account and routing number", USDC: "USDC wallet address" };

function validDestination(m: PayoutMethod, d: string) {
  if (m === "PayPal") return /^\S+@\S+\.\S+$/.test(d);
  if (m === "Bank transfer") return d.length >= 8;
  return d.length >= 26;
}

function Payouts() {
  const s = useEarnings(); const router = useRouter();
  useEffect(() => service.start(), []);
  const [method, setMethod] = useState<PayoutMethod>("PayPal"); const [dest, setDest] = useState(""); const [amount, setAmount] = useState("5.00");
  const [confirmIdentity, setConfirmIdentity] = useState(false); const [review, setReview] = useState(false);
  const [error, setError] = useState(""); const [busy, setBusy] = useState(false);
  const [approval, setApproval] = useState<{ id: string; gross: number; method: PayoutMethod } | null>(null);
  const key = useRef<string>(crypto.randomUUID()); // idempotency key: one per payout attempt

  const gross = Math.round((parseFloat(amount) || 0) * 100);
  const fee = feeCents(gross);
  const availableCents = Math.floor(s.balanceMicros / 10_000);

  async function submit() {
    setError("");
    if (gross < MIN_PAYOUT_CENTS) return setError("Minimum payout is $5.00.");
    if (gross > availableCents) return setError("Amount is more than your available balance.");
    if (!validDestination(method, dest.trim())) return setError(method === "PayPal" ? "Enter the email linked to your PayPal." : "Check your payout account details.");
    if (!confirmIdentity) return setError("Confirm your identity details and the fee.");
    if (!review) return setReview(true); // first click shows the fee; second click confirms
    setBusy(true);
    try {
      const p = await service.requestPayout({ method, destination: dest.trim(), grossCents: gross, idempotencyKey: key.current });
      key.current = crypto.randomUUID();
      setReview(false);
      setApproval({ id: p.id, gross, method });
    } catch (e) { setError(e instanceof ApiError || e instanceof Error ? e.message : "Payout failed."); }
    finally { setBusy(false); }
  }
  // A changed form is a different request, so it gets a new idempotency key; an unchanged retry keeps its key.
  const resetReview = () => { setReview(false); key.current = crypto.randomUUID(); };

  return (
    <div className="card mx-auto max-w-md space-y-3">
      <h1 className="text-2xl font-extrabold">Withdraw</h1>
      <p>Available: <b>{usdCents(availableCents)}</b> · Minimum $5.00 · Fee {FEE_PERCENT}%</p>
      <div><label htmlFor="m" className="text-sm font-medium">Method</label>
        <select id="m" className="field" value={method} onChange={(e) => { setMethod(e.target.value as PayoutMethod); resetReview(); }}>{METHODS.map((m) => <option key={m}>{m}</option>)}</select></div>
      <div><label htmlFor="d" className="text-sm font-medium">Account or address</label>
        <input id="d" className="field" placeholder={PLACEHOLDER[method]} value={dest} onChange={(e) => { setDest(e.target.value); resetReview(); }} /></div>
      <div><label htmlFor="a" className="text-sm font-medium">Amount (USD)</label>
        <input id="a" type="number" min="5" step="0.01" className="field" value={amount} onChange={(e) => { setAmount(e.target.value); resetReview(); }} />
        <p className="muted mt-1">Fee {usdCents(fee)} · you receive {usdCents(gross - fee)}</p></div>
      <p className="rounded-lg bg-blue-50 p-3 text-sm text-blue-900 dark:bg-blue-950 dark:text-blue-100">A {FEE_PERCENT}% fee is taken from every withdrawal and shown before you confirm. First payout requires identity details. US users complete a W-9 once earnings pass $600 a year.</p>
      <label className="flex gap-2 text-sm"><input type="checkbox" className="mt-1" checked={confirmIdentity} onChange={(e) => setConfirmIdentity(e.target.checked)} />
        <span>The name and country on this payout account match my identity details, and I accept the {FEE_PERCENT}% fee shown above.</span></label>
      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
      <button className="btn w-full" disabled={busy} onClick={submit}>{review ? `Confirm: you receive ${usdCents(gross - fee)}` : "Review payout"}</button>
      {approval && (
        <ApprovalOverlay outcome={earningsMode === "backend" ? "review" : "approved"} amount={usdCents(approval.gross - feeCents(approval.gross))} method={approval.method} fee={usdCents(feeCents(approval.gross))}
          onApproved={() => { if (earningsMode !== "backend") mockEarnings.markApproved(approval.id); }} onDone={() => { setApproval(null); router.push("/dashboard"); }} />
      )}
    </div>
  );
}
export default function Page() { return <RequireAuth><Payouts /></RequireAuth>; }
