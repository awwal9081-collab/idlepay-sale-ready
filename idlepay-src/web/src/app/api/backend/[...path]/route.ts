import { NextRequest, NextResponse } from "next/server";
import { backendUrl, callBackend, crossOrigin, forbidden, notFound, unavailable, upstreamHeaders } from "@/lib/proxy";

// Same-origin proxy for the signed-in API. Only these routes are forwarded; the partner API, payout "send"
// and everything else stay unreachable from the browser. The caller's bearer token is passed through.
const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
const ALLOWED: { method: string; pattern: RegExp }[] = [
  { method: "GET", pattern: /^sharing$/ },
  { method: "POST", pattern: /^sharing\/(consent|withdraw)$/ },
  { method: "PUT", pattern: /^sharing\/settings$/ },
  { method: "GET", pattern: /^earnings\/(summary|ledger)$/ },
  { method: "GET", pattern: new RegExp(`^payouts(/${UUID})?$`) },
  { method: "POST", pattern: /^payouts$/ },
  { method: "GET", pattern: /^admin\/payouts$/ },
  { method: "POST", pattern: new RegExp(`^admin/payouts/${UUID}/(approve|reject)$`) },
];

async function handle(req: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path: routePath } = await context.params;
  const backend = backendUrl();
  if (!backend) return NextResponse.json({ detail: "Server is not configured" }, { status: 500 });
  const path = routePath.join("/");
  if (!ALLOWED.some((rule) => rule.method === req.method && rule.pattern.test(path))) return notFound();
  if (crossOrigin(req)) return forbidden();

  const body = req.method === "GET" ? undefined : await req.text();
  const { upstream, data } = await callBackend(`${backend}/${path}${req.nextUrl.search}`,
    { method: req.method, headers: upstreamHeaders(req), body });
  if (!upstream) return unavailable();
  const retryAfter = upstream.headers.get("retry-after");
  return NextResponse.json(data ?? { detail: "Unexpected response from service" },
    { status: upstream.status, headers: retryAfter ? { "retry-after": retryAfter } : undefined });
}

export const GET = handle;
export const POST = handle;
export const PUT = handle;
export const dynamic = "force-dynamic";
