import { ApiError, auth } from "./api";
import { getAccessToken, setAccessToken } from "./session";

/** Call the signed-in API through the same-origin proxy. Retries once after refreshing an expired access token. */
export async function bff<T>(path: string, init: { method?: string; body?: unknown; headers?: Record<string, string> } = {}, retry = true): Promise<T> {
  const token = getAccessToken();
  let res: Response;
  try {
    res = await fetch(`/api/backend/${path}`, {
      method: init.method ?? "GET", cache: "no-store",
      headers: { "content-type": "application/json", ...(token ? { authorization: `Bearer ${token}` } : {}), ...init.headers },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
    });
  } catch {
    throw new ApiError(0, "Can’t reach the server. Check your connection and try again.");
  }
  if (res.status === 401 && retry) {
    try { setAccessToken(await auth.refresh()); } catch { throw new ApiError(401, "Your session has expired. Please log in again."); }
    return bff<T>(path, init, false);
  }
  let data: any = null;
  try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : "Please check the form and try again.";
    throw new ApiError(res.status, res.status === 429 ? "Too many attempts. Please wait a few minutes." : detail);
  }
  return data as T;
}
