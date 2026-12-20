"use client";
import { useEffect, useRef, useState } from "react";

const STEPS = ["Request submitted", "Identity and fee check", "Fraud screening", "Payout approved"];
const REVIEW_STEPS = ["Request submitted", "Balance reserved", "Fee calculated", "Sent for review"];

// outcome "approved" is the demo ending. "review" is the real ending: every real payout waits for a person to approve it.
export default function ApprovalOverlay({ amount, method, fee, outcome = "approved", onApproved, onDone }:
  { amount: string; method: string; fee: string; outcome?: "approved" | "review"; onApproved: () => void; onDone: () => void }) {
  const STEPS_USED = outcome === "review" ? REVIEW_STEPS : STEPS;
  const [step, setStep] = useState(-1); // step in progress; the last index means approved
  const titleRef = useRef<HTMLHeadingElement>(null);
  const doneRef = useRef<HTMLButtonElement>(null);
  const approved = step >= STEPS_USED.length - 1;

  useEffect(() => {
    titleRef.current?.focus();
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const timers = STEPS_USED.map((_, i) => window.setTimeout(() => setStep(i), reduced ? 0 : 800 * (i + 1)));
    return () => timers.forEach(clearTimeout);
  }, []);
  useEffect(() => { if (approved) { onApproved(); doneRef.current?.focus(); } }, [approved]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape" && approved) onDone(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [approved, onDone]);

  return (
    <div className="ov" role="dialog" aria-modal="true" aria-labelledby="ov-title">
      <div className={`w-full max-w-sm rounded-2xl bg-white p-7 text-center text-slate-900 dark:bg-slate-900 dark:text-slate-100 ${approved ? "pay-ok" : "pay-busy"}`}>
        <svg className="ring" viewBox="0 0 100 100" aria-hidden="true">
          <circle cx="50" cy="50" r="46" /><circle className="arc" cx="50" cy="50" r="46" /><path className="tick" d="M30 52 L45 66 L71 36" />
        </svg>
        <h2 id="ov-title" ref={titleRef} tabIndex={-1} className="text-2xl font-extrabold outline-none">
          {approved ? (outcome === "review" ? "Payout requested" : "Payout approved") : "Processing payout…"}
        </h2>
        <p className="muted mt-1" aria-live="polite">
          {approved ? (outcome === "review" ? `${amount} to ${method} (fee ${fee}). It is now waiting for review; we’ll update its status here.` : `${amount} to ${method} (fee ${fee}). Demo: no real transfer.`) : (outcome === "review" ? "Submitting your request…" : "Demo only. No real money moves.")}
        </p>
        <ul className="steps my-4 list-none p-0 text-left text-sm">
          {STEPS_USED.map((s, i) => <li key={s} className={i < step || (approved && i === step) ? "done" : i === step ? "now" : ""}>{s}</li>)}
        </ul>
        <button ref={doneRef} className="btn w-full" disabled={!approved} onClick={onDone}>Done</button>
      </div>
    </div>
  );
}
