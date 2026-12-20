import { NextRequest, NextResponse } from "next/server";
import { backendUrl, callBackend, crossOrigin, forbidden, notFound, unavailable, upstreamHeaders } from "@/lib/proxy";

// Same-origin proxy to the FastAPI auth service. It keeps the refresh token in an httpOnly cookie so browser
// JavaScript never sees it, and avoids CORS entirely.
const COOKIE = "idlepay_rt";
const ALLOWED = new Set(["register", "resend-verification", "verify", "login", "refresh", "logout", "me",
  "admin/2fa/setup", "admin/2fa/enable"]);

function cookieOptions(maxAge: number) {
  return { httpOnly: true, secure: process.env.NODE_ENV === "production", sameSite: "strict" as const, path: "/api/auth", maxAge };
}

async function handle(req: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path: routePath } = await context.params;
  const backend = backendUrl();
  if (!backend) return NextResponse.json({ detail: "Server is not configured" }, { status: 500 });
  const action = routePath.join("/");
  if (!ALLOWED.has(action)) return notFound();
  if (crossOrigin(req)) return forbidden();

  let body: string | undefined;
  if (req.method === "POST") {
    if (action === "refresh" || action === "logout") {
      const refreshToken = req.cookies.get(COOKIE)?.value;
      if (!refreshToken) {
        const res = NextResponse.json(action === "logout" ? { message: "Logged out" } : { detail: "Not signed in" },
          { status: action === "logout" ? 200 : 401 });
        res.cookies.set(COOKIE, "", cookieOptions(0));
        return res;
      }
      body = JSON.stringify({ refresh_token: refreshToken });
    } else {
      body = await req.text();
    }
  }

  const { upstream, data } = await callBackend(`${backend}/auth/${action}`,
    { method: req.method, headers: upstreamHeaders(req), body });
  if (!upstream) return unavailable();

  // Move the refresh token out of the JSON body and into the httpOnly cookie.
  let newRefreshToken: string | null = null;
  if (upstream.ok && data && !Array.isArray(data) && typeof data.refresh_token === "string") {
    newRefreshToken = data.refresh_token;
    delete data.refresh_token;
  }
  const retryAfter = upstream.headers.get("retry-after");
  const res = NextResponse.json(data ?? { detail: "Unexpected response from service" },
    { status: upstream.status, headers: retryAfter ? { "retry-after": retryAfter } : undefined });
  if (newRefreshToken) {
    const days = Number(process.env.REFRESH_COOKIE_DAYS ?? 7);
    res.cookies.set(COOKIE, newRefreshToken, cookieOptions(Math.round(days * 86400)));
  } else if (action === "logout" || (action === "refresh" && upstream.status === 401)) {
    res.cookies.set(COOKIE, "", cookieOptions(0));
  }
  return res;
}

export const GET = handle;
export const POST = handle;
export const dynamic = "force-dynamic";
