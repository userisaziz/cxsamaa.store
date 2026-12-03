jest.mock("expo-secure-store", () => {
  const store = new Map<string, string>();
  return {
    getItemAsync: async (k: string) => store.get(k) ?? null,
    setItemAsync: async (k: string, v: string) => void store.set(k, v),
    deleteItemAsync: async (k: string) => void store.delete(k),
  };
});

import { MobileApi } from "../src/lib/api";
import { restoreAccount, signIn, signOut, SignInError, tokenSource } from "../src/lib/session";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const loginBody = (role: string, salespersonId: string | null) => ({
  access_token: "access-1",
  refresh_token: "refresh-1",
  token_type: "bearer",
  user: { id: "u1", email: "a@b.co", full_name: "Asha Rao", role, salesperson_id: salespersonId },
});

describe("sign-in", () => {
  afterEach(async () => {
    await signOut();
    jest.restoreAllMocks();
  });

  it("stores the salesperson account after a valid sign-in", async () => {
    jest.spyOn(globalThis, "fetch").mockResolvedValueOnce(json(loginBody("salesperson", "sp-9")));
    const account = await signIn("a@b.co", "pw");
    expect(account).toEqual({ salespersonId: "sp-9", fullName: "Asha Rao", email: "a@b.co" });
    expect(await restoreAccount()).toEqual(account);
  });

  it("refuses an account that is not a salesperson and keeps nothing", async () => {
    jest.spyOn(globalThis, "fetch").mockResolvedValueOnce(json(loginBody("store_manager", null)));
    await expect(signIn("a@b.co", "pw")).rejects.toBeInstanceOf(SignInError);
    expect(await restoreAccount()).toBeNull();
  });

  it("shows a plain message for a wrong password", async () => {
    jest.spyOn(globalThis, "fetch").mockResolvedValueOnce(json({ detail: "Invalid" }, 401));
    await expect(signIn("a@b.co", "wrong")).rejects.toThrow("don't match");
  });
});

describe("access token renewal", () => {
  afterEach(async () => {
    await signOut();
    jest.restoreAllMocks();
  });

  it("retries once with a refreshed token when the API says 401", async () => {
    const spy = jest.spyOn(globalThis, "fetch").mockResolvedValueOnce(json(loginBody("salesperson", "sp-9")));
    await signIn("a@b.co", "pw");

    // Every request goes through global fetch: the API call and the refresh.
    const seen: Array<{ path: string; auth: string | null }> = [];
    spy.mockImplementation((async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input));
      const path = url.pathname.replace(/^\/api\/v1/, "");
      const auth = (init?.headers as Record<string, string> | undefined)?.Authorization ?? null;
      seen.push({ path, auth });
      if (path === "/auth/refresh") return json({ access_token: "access-2", refresh_token: "refresh-2" });
      return auth === "Bearer access-2"
        ? json({ salesperson_id: "sp-9", consent: "granted", voiceprint_id: null, voiceprint_status: "enrolled" })
        : json({ detail: "expired" }, 401);
    }) as typeof fetch);

    const api = new MobileApi("http://api", tokenSource);
    const status = await api.status("sp-9");
    expect(status.voiceprint_status).toBe("enrolled");
    expect(seen.map((s) => s.path)).toEqual(["/enrollment/status/sp-9", "/auth/refresh", "/enrollment/status/sp-9"]);
    expect(seen[2].auth).toBe("Bearer access-2");
  });
});
