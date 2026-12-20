import { NextRequest, NextResponse } from "next/server";

// Shared helpers for the same-origin proxies in /api/auth and /api/backend.
export function backendUrl(): string | null {
  const url = process.env.BACKEND_URL;
  return url ? url.replace(/\/$/, "") : null;
}

/** Reject cross-origin state-changing requests (defence in depth on top of SameSite cookies and bearer tokens). */
export function crossOrigin(req: NextRequest): boolean {
  if (req.method === "GET") return false;
  const origin = req.headers.get("origin");
  if (!origin) return false;
  try { return new URL(origin).host !== req.headers.get("host"); } catch { return true; }
}

export function upstreamHeaders(req: NextRequest): Record<string, string> {
  const headers: Record<string, string> = { "content-type": "application/json" };
  for (const name of ["authorization", "idempotency-key"]) {
    const value = req.headers.get(name);
    if (value) headers[name] = value;
  }
  // Only pass the client address on when this app sits behind a proxy that overwrites X-Forwarded-For.
  if (process.env.TRUST_PROXY_HEADERS === "true") {
    const forwarded = req.headers.get("x-forwarded-for");
    if (forwarded) headers["x-forwarded-for"] = forwarded;
  }
  return headers;
}

export async function callBackend(url: string, init: { method: string; headers: Record<string, string>; body?: string }) {
  try {
    const upstream = await fetch(url, { ...init, cache: "no-store" });
    let data: Record<string, unknown> | unknown[] | null = null;
    try { data = await upstream.json(); } catch { data = null; }
    return { upstream, data };
  } catch {
    return { upstream: null, data: null };
  }
}

export const unavailable = () => NextResponse.json({ detail: "Service temporarily unavailable" }, { status: 502 });
export const forbidden = () => NextResponse.json({ detail: "Forbidden" }, { status: 403 });
export const notFound = () => NextResponse.json({ detail: "Not found" }, { status: 404 });
