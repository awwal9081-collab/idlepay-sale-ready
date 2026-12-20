// Auth client. Real mode talks to this app's /api/auth proxy (which talks to the FastAPI
// backend). Mock mode keeps fake accounts in memory so the UI works without a backend.

export const TERMS_VERSION = process.env.NEXT_PUBLIC_TERMS_VERSION ?? "1.0";
const MODE = process.env.NEXT_PUBLIC_AUTH_MODE ?? (process.env.NODE_ENV === "production" ? "backend" : "mock");

export class ApiError extends Error {
  constructor(public status: number, message: string, public retryAfter?: number) { super(message); }
}

export type LoginResult = { access_token?: string | null; setup_token?: string | null; requires_2fa_setup?: boolean };
export type AuthApi = {
  register(email: string, password: string): Promise<void>;
  resend(email: string): Promise<void>;
  verify(token: string, password: string): Promise<void>;
  login(email: string, password: string, totp?: string): Promise<LoginResult>;
  refresh(): Promise<string>;
  logout(): Promise<void>;
  me(accessToken: string): Promise<{ email: string; role: string }>;
  setup2fa(setupToken: string): Promise<{ secret: string; provisioning_uri: string }>;
  enable2fa(setupToken: string, code: string): Promise<void>;
};

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/auth/${path}`, { ...init, headers: { "content-type": "application/json", ...init.headers }, cache: "no-store" });
  } catch {
    throw new ApiError(0, "Can’t reach the server. Check your connection and try again.");
  }
  let data: any = null;
  try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : "Please check the form and try again.";
    const retry = Number(res.headers.get("retry-after")) || undefined;
    throw new ApiError(res.status, res.status === 429 ? "Too many attempts. Please wait a few minutes." : detail, retry);
  }
  return data as T;
}

const post = (path: string, body: unknown) => call<any>(path, { method: "POST", body: JSON.stringify(body) });

let inflightRefresh: Promise<string> | null = null; // dedupes React strict-mode double calls

const realAuth: AuthApi = {
  async register(email, password) {
    await post("register", { email, password, age_confirmed: true, terms_version: TERMS_VERSION });
  },
  async resend(email) { await post("resend-verification", { email }); },
  async verify(token, password) { await post("verify", { token, password }); },
  login: (email, password, totp) => post("login", { email, password, ...(totp ? { totp_code: totp } : {}) }),
  refresh() {
    if (!inflightRefresh) {
      inflightRefresh = post("refresh", {}).then((r) => r.access_token as string).finally(() => { inflightRefresh = null; });
    }
    return inflightRefresh;
  },
  async logout() { await post("logout", {}); },
  me: (accessToken) => call("me", { headers: { authorization: `Bearer ${accessToken}` } }),
  setup2fa: (setupToken) => call("admin/2fa/setup", { method: "POST", headers: { authorization: `Bearer ${setupToken}` } }),
  async enable2fa(setupToken, code) {
    await call("admin/2fa/enable", { method: "POST", headers: { authorization: `Bearer ${setupToken}` }, body: JSON.stringify({ code }) });
  },
};

// ---- mock mode (demo only: fake accounts live in memory and vanish on reload) ----
const mockUsers = new Map<string, string>();
let mockSession: string | null = null;
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

const mockAuth: AuthApi = {
  async register(email, password) {
    await wait(500);
    if (password.length < 12) throw new ApiError(422, "Password must be at least 12 characters.");
    if (!mockUsers.has(email.toLowerCase())) mockUsers.set(email.toLowerCase(), password); // mock auto-verifies
  },
  async resend() { await wait(400); },
  async verify() { await wait(400); },
  async login(email, password) {
    await wait(700);
    if (mockUsers.get(email.toLowerCase()) !== password) throw new ApiError(401, "Invalid email or password");
    mockSession = email.toLowerCase();
    return { access_token: "mock-access-token" };
  },
  async refresh() {
    await wait(100);
    if (!mockSession) throw new ApiError(401, "Not signed in");
    return "mock-access-token";
  },
  async logout() { mockSession = null; },
  async me() { return { email: mockSession ?? "demo@example.com", role: "user" }; },
  async setup2fa() { throw new ApiError(400, "Two-factor setup needs the real backend."); },
  async enable2fa() { throw new ApiError(400, "Two-factor setup needs the real backend."); },
};

export const auth: AuthApi = MODE === "backend" ? realAuth : mockAuth;
export const authMode = MODE;
