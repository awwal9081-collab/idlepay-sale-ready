"use client";
import { useState } from "react";
import { useAuth } from "@/lib/auth-context";
import { earningsMode, service, useEarnings } from "@/lib/earnings";

const SUPPORT = process.env.NEXT_PUBLIC_SUPPORT_EMAIL ?? "support@idlepay.example";

export default function Privacy() {
  const { status } = useAuth(); const s = useEarnings();
  const [msg, setMsg] = useState("");
  async function withdraw() {
    try { await service.setSharing(false); setMsg("Sharing consent withdrawn. New usage will not be credited."); }
    catch (e) { setMsg(e instanceof Error ? e.message : "Couldn’t withdraw consent."); }
  }
  return (
    <div className="space-y-4">
      <h1 className="text-3xl font-extrabold">Privacy and your data</h1>
      <section className="card"><h2 className="font-bold">What we collect</h2><p className="mt-1">Your email, payout details (stored encrypted), consent records, and how much bandwidth was shared. We never see or store the sites you visit. We do not sell or share your personal data.</p></section>
      <section className="card space-y-2"><h2 className="font-bold">Your choices</h2>
        <p>You can stop sharing and withdraw consent at any time. To download a copy of your data or delete your account, email <a className="underline" href={`mailto:${SUPPORT}`}>{SUPPORT}</a> from your registered address. Accounts with earnings history are anonymised rather than erased so payment records stay accurate.</p>
        {status === "authed" && (earningsMode !== "backend" || s.sharing) && <button className="btn btn-o" onClick={withdraw}>Withdraw sharing consent</button>}
        {msg && <p role="status" className="muted">{msg}</p>}
      </section>
    </div>
  );
}
