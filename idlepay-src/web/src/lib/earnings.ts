"use client";
import { useSyncExternalStore } from "react";
import { auth } from "./api";
import { bff } from "./backend";
import { DAILY_MAX_GB, MIN_PAYOUT_CENTS, RATE_MICROS_PER_GB, feeCents } from "./money";
import { getAccessToken, setAccessToken } from "./session";
export * from "./money";

export type PayoutMethod = "PayPal" | "Bank transfer" | "USDC";
export type PayoutStatus = "Pending review" | "Approved" | "Sent" | "Rejected";
export type Payout = { id: string; date: string; method: PayoutMethod; grossCents: number; feeCents: number; status: PayoutStatus };
export type Snapshot = {
  balanceMicros: number; sharedGb: number; usedTodayGb: number; capGb: number; sharing: boolean;
  policyVersion: string; payouts: Payout[]; ready: boolean; error: string;
};
export type PayoutRequest = { method: PayoutMethod; destination: string; grossCents: number; idempotencyKey: string };
export type EarningsService = {
  start(): () => void;
  refresh(): Promise<void>;
  setSharing(on: boolean): Promise<void>;
  setCap(gb: number): Promise<void>;
  requestPayout(req: PayoutRequest): Promise<Payout>;
};

export const earningsMode = process.env.NEXT_PUBLIC_EARNINGS_MODE ?? (process.env.NODE_ENV === "production" ? "backend" : "mock");
const WS_URL = process.env.NEXT_PUBLIC_WS_URL ?? "";

const empty: Snapshot = { balanceMicros: 0, sharedGb: 0, usedTodayGb: 0, capGb: 10, sharing: false, policyVersion: "1.0", payouts: [], ready: false, error: "" };
let state: Snapshot = { ...empty, ready: earningsMode !== "backend" };
const listeners = new Set<() => void>();
const set = (patch: Partial<Snapshot>) => { state = { ...state, ...patch }; listeners.forEach((l) => l()); };
const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong.");

// ---------------- mock service (demo only: simulated earnings, nothing leaves the browser) ----------------
export const mockEarnings = {
  reset() { state = { ...empty, ready: earningsMode !== "backend" }; listeners.forEach((l) => l()); },
  markApproved(id: string) { set({ payouts: state.payouts.map((p) => (p.id === id ? { ...p, status: "Approved" } : p)) }); },
};

const mockService: EarningsService = {
  start() {
    const id = setInterval(() => {
      if (!state.sharing || state.usedTodayGb >= state.capGb) return;
      const gb = Math.min(0.2 + Math.random() * 0.4, state.capGb - state.usedTodayGb);
      set({ usedTodayGb: state.usedTodayGb + gb, sharedGb: state.sharedGb + gb, balanceMicros: state.balanceMicros + Math.round(gb * RATE_MICROS_PER_GB) });
    }, 400);
    return () => clearInterval(id);
  },
  async refresh() {},
  async setSharing(on) { set({ sharing: on }); },
  async setCap(gb) { set({ capGb: Math.min(gb, DAILY_MAX_GB) }); },
  async requestPayout(req) {
    await new Promise((r) => setTimeout(r, 300));
    if (req.grossCents < MIN_PAYOUT_CENTS) throw new Error("Minimum payout is $5.00");
    if (req.grossCents * 10_000 > state.balanceMicros) throw new Error("Amount is more than your available balance");
    const payout: Payout = { id: req.idempotencyKey, date: new Date().toLocaleDateString(), method: req.method,
      grossCents: req.grossCents, feeCents: feeCents(req.grossCents), status: "Pending review" };
    set({ balanceMicros: state.balanceMicros - req.grossCents * 10_000, payouts: [payout, ...state.payouts] });
    return payout;
  },
};

// ---------------- backend service (real API through the same-origin proxy) ----------------
type PayoutDto = { id: string; method: PayoutMethod; gross_cents: number; fee_cents: number; status: string; created_at: string };
type BalanceDto = { balance_micros: number; shared_gb: number; used_today_gb: number; cap_gb: number };
const STATUS: Record<string, PayoutStatus> = { pending_review: "Pending review", approved: "Approved", sent: "Sent", rejected: "Rejected" };
const toPayout = (p: PayoutDto): Payout => ({ id: p.id, date: new Date(p.created_at).toLocaleDateString(), method: p.method,
  grossCents: p.gross_cents, feeCents: p.fee_cents, status: STATUS[p.status] ?? "Pending review" });
const applyBalance = (b: BalanceDto) => set({ balanceMicros: b.balance_micros, sharedGb: b.shared_gb, usedTodayGb: b.used_today_gb });

async function refreshAll() {
  try {
    const [summary, sharing, payouts] = await Promise.all([
      bff<BalanceDto>("earnings/summary"),
      bff<{ active: boolean; daily_cap_gb: number; current_policy_version: string }>("sharing"),
      bff<PayoutDto[]>("payouts"),
    ]);
    applyBalance(summary);
    set({ capGb: sharing.daily_cap_gb, sharing: sharing.active, policyVersion: sharing.current_policy_version,
      payouts: payouts.map(toPayout), ready: true, error: "" });
  } catch (e) { set({ error: message(e), ready: true }); }
}

function openSocket(isStopped: () => boolean): () => void {
  // The proxy cannot carry WebSockets, so the browser connects to the API directly (CORS_ORIGINS must list this site).
  let socket: WebSocket | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const connect = async () => {
    if (isStopped()) return;
    try { setAccessToken(await auth.refresh()); } catch { timer = setTimeout(connect, 5000); return; }
    socket = new WebSocket(WS_URL);
    socket.onopen = () => { try { socket?.send(JSON.stringify({ type: "auth", token: getAccessToken() ?? "" })); } catch { /* retry on close */ } };
    socket.onmessage = (event) => {
      try { const m = JSON.parse(event.data); if (m.type === "balance") applyBalance(m); } catch { /* ignore */ }
    };
    socket.onclose = () => { if (!isStopped()) timer = setTimeout(connect, 1500); };
  };
  connect();
  return () => { clearTimeout(timer); socket?.close(); };
}

const backendService: EarningsService = {
  start() {
    let stopped = false;
    refreshAll();
    const closeSocket = WS_URL ? openSocket(() => stopped) : () => {};
    // Live updates arrive over the socket when it is configured; otherwise (and for payout status) poll.
    const poll = setInterval(refreshAll, WS_URL ? 30_000 : 5_000);
    return () => { stopped = true; clearInterval(poll); closeSocket(); };
  },
  refresh: refreshAll,
  async setSharing(on) {
    if (on) await bff("sharing/consent", { method: "POST", body: { policy_version: state.policyVersion, daily_cap_gb: state.capGb } });
    else await bff("sharing/withdraw", { method: "POST" });
    await refreshAll();
  },
  async setCap(gb) {
    await bff("sharing/settings", { method: "PUT", body: { daily_cap_gb: gb } });
    await refreshAll();
  },
  async requestPayout(req) {
    const dto = await bff<PayoutDto>("payouts", { method: "POST", headers: { "Idempotency-Key": req.idempotencyKey },
      body: { method: req.method, destination: req.destination, gross_cents: req.grossCents } });
    await refreshAll();
    return toPayout(dto);
  },
};

export const service: EarningsService = earningsMode === "backend" ? backendService : mockService;
export function useEarnings(): Snapshot {
  return useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, () => state, () => state);
}
