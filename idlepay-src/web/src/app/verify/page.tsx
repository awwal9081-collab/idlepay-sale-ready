"use client";
import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { ApiError, auth } from "@/lib/api";

export default function Verify() {
  const [token, setToken] = useState<string | null>(null);
  const [password, setPassword] = useState(""); const [busy, setBusy] = useState(false);
  const [error, setError] = useState(""); const [done, setDone] = useState(false);

  useEffect(() => {
    // The token travels in the URL fragment so it is never sent to a server or written to logs.
    const t = new URLSearchParams(window.location.hash.slice(1)).get("token");
    setToken(t ?? "");
    if (t) history.replaceState(null, "", window.location.pathname);
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault(); if (!token) return; setError(""); setBusy(true);
    try { await auth.verify(token, password); setDone(true); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Something went wrong."); }
    finally { setBusy(false); }
  }
  if (token === null) return <p className="muted" role="status">Loading…</p>;
  if (done) return (
    <div className="card mx-auto max-w-md" role="status"><h1 className="text-2xl font-extrabold">Email verified</h1>
      <p className="muted mt-2">You can log in now.</p><Link href="/login" className="btn mt-4">Log in</Link></div>
  );
  if (!token) return (
    <div className="card mx-auto max-w-md"><h1 className="text-2xl font-extrabold">Verification link missing</h1>
      <p className="muted mt-2">Open the link from your email. It expires after 24 hours; you can request a new one from the sign-up page.</p></div>
  );
  return (
    <form onSubmit={submit} className="card mx-auto max-w-md space-y-3">
      <h1 className="text-2xl font-extrabold">Confirm your email</h1>
      <p className="muted">Enter the password you chose when you signed up. This proves the person who owns this inbox is the one who created the account.</p>
      <div><label htmlFor="pw" className="text-sm font-medium">Password</label>
        <input id="pw" type="password" autoComplete="current-password" className="field" value={password} onChange={(e) => setPassword(e.target.value)} required /></div>
      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
      <button className="btn w-full" disabled={busy}>{busy ? (<><span className="spin" />Verifying…</>) : "Verify email"}</button>
    </form>
  );
}
