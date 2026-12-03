import { Platform } from "react-native";
import * as SecureStore from "expo-secure-store";

/**
 * Secure storage on the phone. Expo's secure store has no web version, so the web preview uses
 * localStorage instead: fine for trying the app in a browser, not for real salespeople.
 */
const storage = {
  get: (k: string): Promise<string | null> =>
    Platform.OS === "web"
      ? Promise.resolve(globalThis.localStorage?.getItem(k) ?? null)
      : SecureStore.getItemAsync(k),
  set: (k: string, v: string): Promise<void> =>
    Platform.OS === "web"
      ? Promise.resolve(globalThis.localStorage?.setItem(k, v))
      : SecureStore.setItemAsync(k, v),
  remove: (k: string): Promise<void> =>
    Platform.OS === "web"
      ? Promise.resolve(globalThis.localStorage?.removeItem(k))
      : SecureStore.deleteItemAsync(k),
};

/**
 * Sign-in for the salesperson app. Email and password go to the same
 * /auth/login the admin app uses. Tokens are kept in the device's secure
 * storage, never in the bundle, and the access token is renewed from the
 * refresh token when the API says it has expired.
 */

// The API address is not a secret, so a build-time value is fine.
export const API_BASE_URL = process.env.EXPO_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

const STORE_KEY = "samaa.session.v1";

export interface Account {
  salespersonId: string;
  fullName: string;
  email: string;
}

interface Stored {
  accessToken: string;
  refreshToken: string;
  account: Account;
}

interface LoginBody {
  access_token: string;
  refresh_token: string;
  user: { id: string; email: string; full_name: string; role: string; salesperson_id: string | null };
}

export class SignInError extends Error {}

async function readStored(): Promise<Stored | null> {
  const raw = await storage.get(STORE_KEY);
  return raw ? (JSON.parse(raw) as Stored) : null;
}

async function writeStored(value: Stored | null): Promise<void> {
  if (value === null) {
    await storage.remove(STORE_KEY);
  } else {
    await storage.set(STORE_KEY, JSON.stringify(value));
  }
}

/** Signs in and remembers the account on this device. */
export async function signIn(email: string, password: string): Promise<Account> {
  const res = await fetch(`${API_BASE_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: email.trim(), password }),
  });
  if (res.status === 401) throw new SignInError("That email and password don't match. Try again.");
  if (!res.ok) throw new SignInError("We couldn't sign you in right now. Check your connection and try again.");

  const body = (await res.json()) as LoginBody;
  // The API sends roles in upper case (SALESPERSON); compare without case.
  if (body.user.role.toUpperCase() !== "SALESPERSON" || !body.user.salesperson_id) {
    throw new SignInError("This account isn't set up for voice enrolment. Ask your store manager.");
  }
  const account: Account = {
    salespersonId: body.user.salesperson_id,
    fullName: body.user.full_name,
    email: body.user.email,
  };
  await writeStored({ accessToken: body.access_token, refreshToken: body.refresh_token, account });
  return account;
}

/** The account from the last sign-in, if this device still has one. */
export async function restoreAccount(): Promise<Account | null> {
  return (await readStored())?.account ?? null;
}

/** Forgets the tokens on this device. The server keeps no session state to clear. */
export async function signOut(): Promise<void> {
  await writeStored(null);
}

/** Fetches a new access token with the stored refresh token. Signs out if that fails. */
async function refreshAccessToken(): Promise<string> {
  const stored = await readStored();
  if (!stored) throw new SignInError("Please sign in again.");

  const res = await fetch(`${API_BASE_URL}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: stored.refreshToken }),
  });
  if (!res.ok) {
    await signOut();
    throw new SignInError("Your sign-in has expired. Please sign in again.");
  }
  const body = (await res.json()) as { access_token: string; refresh_token: string };
  await writeStored({ ...stored, accessToken: body.access_token, refreshToken: body.refresh_token });
  return body.access_token;
}

/** Token source for the API client: the stored access token, renewed on demand. */
export const tokenSource = {
  async current(): Promise<string> {
    const stored = await readStored();
    if (!stored) throw new SignInError("Please sign in again.");
    return stored.accessToken;
  },
  refresh: refreshAccessToken,
};
