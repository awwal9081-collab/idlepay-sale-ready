"use client";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { ApiError, auth } from "@/lib/api";

export default function Signup() {
  const [email, setEmail] = useState(""); const [password, setPassword] = useState("");
  const [age, setAge] = useState(false); const [terms, setTerms] = useState(false);
  const [busy, setBusy] = useState(false); const [error, setError] = useState(""); const [sent, setSent] = useState(false); const [note, setNote] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault(); setError("");
    if (password.length < 12) return setError("Use a password of at least 12 characters.");
    if (!age || !terms) return setError("Please accept both consent boxes to continue.");
    setBusy(true);
    try { await auth.register(email.trim(), password); setSent(true); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Something went wrong."); }
    finally { setBusy(false); }
  }
  async function resend() {
    setNote("");
    try { await auth.resend(email.trim()); setNote("If the account is waiting for verification, a new email is on its way."); }
    catch (err) { setNote(err instanceof ApiError ? err.message : "Couldn’t resend right now."); }
  }

  if (sent) return (
    <div className="card mx-auto max-w-md" role="status">
      <h1 className="text-2xl font-extrabold">Check your email</h1>
      <p className="muted mt-2">If registration is possible for this address, we’ve sent a verification link. Open it and enter your password to finish. The link expires in 24 hours.</p>
      <button className="btn btn-o mt-4" onClick={resend}>Resend email</button>
      {note && <p className="muted mt-3">{note}</p>}
      <p className="muted mt-4">Already verified? <Link className="underline" href="/login">Log in</Link></p>
    </div>
  );
  return (
    <form onSubmit={submit} className="card mx-auto max-w-md space-y-3" noValidate>
      <h1 className="text-2xl font-extrabold">Create your account</h1>
      <div><label htmlFor="email" className="text-sm font-medium">Email</label>
        <input id="email" type="email" autoComplete="email" className="field" value={email} onChange={(e) => setEmail(e.target.value)} required /></div>
      <div><label htmlFor="pw" className="text-sm font-medium">Password (12+ characters)</label>
        <input id="pw" type="password" autoComplete="new-password" className="field" value={password} onChange={(e) => setPassword(e.target.value)} required /></div>
      <label className="flex gap-2 text-sm"><input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} className="mt-1" />
        <span>I agree to the Terms and Privacy Policy, and consent to sharing idle bandwidth as described on the Transparency page. I can withdraw consent any time.</span></label>
      <label className="flex gap-2 text-sm"><input type="checkbox" checked={age} onChange={(e) => setAge(e.target.checked)} className="mt-1" />
        <span>I’m 18 or older and my network plan or ISP allows bandwidth sharing.</span></label>
      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
      <button className="btn w-full" disabled={busy}>{busy ? (<><span className="spin" />Creating your account…</>) : "Create account"}</button>
      <p className="muted">Already have an account? <Link className="underline" href="/login">Log in</Link></p>
    </form>
  );
}
