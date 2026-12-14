import type { components } from "./schema";

export type Schemas = components["schemas"];

const TOKEN_KEY = "samaa.admin.token";
const REFRESH_KEY = "samaa.admin.refresh";
/** Fired on window when the session cannot be refreshed; App signs out. */
export const SESSION_EXPIRED_EVENT = "samaa:session-expired";
const BASE_KEY = "samaa.admin.base";

export function getBaseUrl(): string {
  return localStorage.getItem(BASE_KEY) ?? "http://localhost:8000/api/v1";
}
export function setBaseUrl(url: string): void {
  localStorage.setItem(BASE_KEY, url.replace(/\/+$/, ""));
}
export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) ?? "";
}
export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}
export function setSession(access: string, refresh: string): void {
  localStorage.setItem(TOKEN_KEY, access);
  localStorage.setItem(REFRESH_KEY, refresh);
}
export function clearSession(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

let refreshing: Promise<boolean> | null = null;

/**
 * Exchange the refresh token for a new access token. Concurrent 401s share one
 * refresh, so a burst of failing requests does not race several refreshes.
 */
function refreshSession(): Promise<boolean> {
  if (!refreshing) {
    refreshing = (async () => {
      const refresh = localStorage.getItem(REFRESH_KEY);
      if (!refresh) return false;
      try {
        const res = await fetch(`${getBaseUrl()}/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({ refresh_token: refresh }),
        });
        if (!res.ok) return false;
        const out = (await res.json()) as { access_token: string; refresh_token: string };
        setSession(out.access_token, out.refresh_token);
        return true;
      } catch {
        return false;
      }
    })().finally(() => {
      refreshing = null;
    });
  }
  return refreshing;
}

function expireSession(): void {
  clearSession();
  window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
}

/**
 * fetch with the session token. On 401 it refreshes once and retries; if that
 * fails the session is cleared and the app returns to sign-in.
 */
export async function authedFetch(url: string, init: RequestInit = {}): Promise<Response> {
  const send = () => {
    const headers = new Headers(init.headers);
    const token = getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return fetch(url, { ...init, headers });
  };
  let res = await send();
  if (res.status === 401 && !url.includes("/auth/")) {
    if (await refreshSession()) {
      res = await send();
    }
    if (res.status === 401) expireSession();
  }
  return res;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** Typed JSON request. Paths are relative to the API base (which ends in /api/v1). */
export async function api<T>(
  method: "GET" | "POST" | "PUT" | "DELETE",
  path: string,
  body?: unknown,
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const res = await authedFetch(`${getBaseUrl()}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      /* no JSON body */
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function errorText(e: unknown): string {
  if (e instanceof ApiError) return `HTTP ${e.status}: ${e.message}`;
  return e instanceof Error ? e.message : String(e);
}

/** Fetch a protected binary resource (audio) with the session token and return an object URL. */
export async function apiBlobUrl(path: string): Promise<string> {
  const res = await authedFetch(`${getBaseUrl()}${path}`);
  if (!res.ok) throw new ApiError(res.status, res.statusText);
  return URL.createObjectURL(await res.blob());
}
