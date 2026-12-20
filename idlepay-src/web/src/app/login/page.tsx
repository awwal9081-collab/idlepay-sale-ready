"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { ApiError, auth } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function Login() {
  const { login, status } = useAuth(); const router = useRouter();
  const [email, setEmail] = useState(""); const [password, setPassword] = useState(""); const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false); const [error, setError] = useState(""); const [setupToken, setSetupToken] = useState<string | null>(null);
  useEffect(() => { if (status === "authed") router.replace("/dashboard"); }, [status, router]);

  async function submit(e: FormEvent) {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      const result = await login(email.trim(), password, code.trim() || undefined);
      if (result.requires_2fa_setup && result.setup_token) setSetupToken(result.setup_token); // admin must enrol two-factor first
    } catch (err) { setError(err instanceof ApiError ? err.message : "Something went wrong."); }
    finally { setBusy(false); }
  }
  if (setupToken) return <TwoFactorSetup token={setupToken} />;
  return (
    <form onSubmit={submit} className="card mx-auto max-w-md space-y-3" noValidate>
      <h1 className="text-2xl font-extrabold">Welcome back</h1>
      <div><label htmlFor="email" className="text-sm font-medium">Email</label>
        <input id="email" type="email" autoComplete="email" className="field" value={email} onChange={(e) => setEmail(e.target.value)} required /></div>
      <div><label htmlFor="pw" className="text-sm font-medium">Password</label>
        <input id="pw" type="password" autoComplete="current-password" className="field" value={password} onChange={(e) => setPassword(e.target.value)} required /></div>
      <details><summary className="muted cursor-pointer">Administrator code</summary>
        <label htmlFor="totp" className="mt-2 block text-sm font-medium">6-digit code</label>
        <input id="totp" inputMode="numeric" autoComplete="one-time-code" className="field" value={code} onChange={(e) => setCode(e.target.value)} /></details>
      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
      <button className="btn w-full" disabled={busy}>{busy ? (<><span className="spin" />Signing you in…</>) : "Log in"}</button>
      <p className="muted">New here? <Link className="underline" href="/signup">Sign up</Link> · Didn’t get the verification email? Use “Resend” after signing up.</p>
    </form>
  );
}

function TwoFactorSetup({ token }: { token: string }) {
  const [info, setInfo] = useState<{ secret: string; provisioning_uri: string } | null>(null);
  const [code, setCode] = useState(""); const [error, setError] = useState(""); const [done, setDone] = useState(false);
  async function start() { setError(""); try { setInfo(await auth.setup2fa(token)); } catch (e) { setError(e instanceof ApiError ? e.message : "Something went wrong."); } }
  async function confirm(e: FormEvent) {
    e.preventDefault(); setError("");
    try { await auth.enable2fa(token, code.trim()); setDone(true); } catch (err) { setError(err instanceof ApiError ? err.message : "Something went wrong."); }
  }
  if (done) return <div className="card mx-auto max-w-md" role="status"><h1 className="text-2xl font-extrabold">Two-factor enabled</h1>
    <p className="muted mt-2">Log in again and enter the 6-digit code from your authenticator app under “Administrator code”.</p></div>;
  return (
    <div className="card mx-auto max-w-md space-y-3">
      <h1 className="text-2xl font-extrabold">Set up two-factor</h1>
      <p className="muted">Administrator accounts need an authenticator app. This setup session lasts five minutes.</p>
      {!info ? <button className="btn" onClick={start}>Generate my secret</button> : (
        <form onSubmit={confirm} className="space-y-3">
          <p className="text-sm">Add this key to your authenticator app (choose “enter a setup key”, time-based):</p>
          <p className="break-all rounded-lg bg-slate-100 p-3 font-mono text-sm dark:bg-slate-800" data-testid="secret">{info.secret}</p>
          <label htmlFor="code" className="block text-sm font-medium">6-digit code from the app</label>
          <input id="code" inputMode="numeric" autoComplete="one-time-code" className="field" value={code} onChange={(e) => setCode(e.target.value)} />
          <button className="btn w-full">Enable two-factor</button>
        </form>)}
      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
    </div>
  );
}
