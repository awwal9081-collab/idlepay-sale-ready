"use client";
import Link from "next/link";
import { useState } from "react";
import { DAILY_MAX_GB, FEE_PERCENT } from "@/lib/earnings";

export default function Home() {
  const [gb, setGb] = useState(10);
  const monthly = gb * 30 * 0.1 * (1 - FEE_PERCENT / 100);
  return (
    <div className="grid items-center gap-8 md:grid-cols-2">
      <div>
        <h1 className="text-4xl font-extrabold tracking-tight md:text-5xl">Get paid for the bandwidth you aren’t using.</h1>
        <p className="muted mt-4 text-lg">Share a slice of your idle connection with vetted partners. You choose when and how much, and you can stop in one tap. Cash out from $5 (a {FEE_PERCENT}% withdrawal fee applies).</p>
        <div className="mt-6 flex gap-3">
          <Link href="/signup" className="btn">Create free account</Link>
          <Link href="/transparency" className="btn btn-o">How the money works</Link>
        </div>
      </div>
      <section className="card" aria-labelledby="est">
        <h2 id="est" className="text-lg font-bold">Estimate your month</h2>
        <label htmlFor="gb" className="mt-3 block text-sm font-medium">Shared per day: <b>{gb}</b> GB</label>
        <input id="gb" type="range" min={1} max={DAILY_MAX_GB} value={gb} onChange={(e) => setGb(+e.target.value)} className="w-full accent-emerald-700" />
        <p className="mt-2 text-5xl font-extrabold text-emerald-700 dark:text-emerald-400">${monthly.toFixed(2)}</p>
        <p className="muted">per month at $0.10/GB after the {FEE_PERCENT}% fee. {DAILY_MAX_GB} GB a day ($10) is the maximum, not typical. Rates are placeholders and vary.</p>
      </section>
    </div>
  );
}
