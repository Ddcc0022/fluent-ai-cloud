import { z } from "zod";

const userSchema = z.object({
  id: z.string(), email: z.string(), display_name: z.string(), cefr_level: z.string().nullable(),
  learning_goal: z.string().nullable(), locale: z.enum(["vi", "en"]), audio_sample_consent: z.boolean(),
});
const authSchema = z.object({ access_token: z.string(), user: userSchema });

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/$/, "");
let accessToken: string | null = null;
let pendingRefresh: Promise<string | null> | null = null;

export function apiPath(path: string): string {
  return `${API_BASE}${path}`;
}

export function hasConfiguredApi(): boolean {
  return API_BASE.length > 0;
}

export function setAccess(token: string | null) { accessToken = token; }

async function parseResponse(response: Response) {
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json() as Promise<unknown>;
}

export async function refreshSession(): Promise<string | null> {
  if (pendingRefresh) return pendingRefresh;
  pendingRefresh = (async () => {
    try {
      const response = await fetch(apiPath("/api/v1/auth/refresh"), { method: "POST", credentials: "include" });
      if (!response.ok) { accessToken = null; return null; }
      const parsed = authSchema.safeParse(await response.json());
      if (!parsed.success) { accessToken = null; return null; }
      accessToken = parsed.data.access_token;
      return accessToken;
    } catch { accessToken = null; return null; }
    finally { pendingRefresh = null; }
  })();
  return pendingRefresh;
}

export async function login(email: string, password: string) {
  const body = { email, password };
  const response = await fetch(apiPath("/api/v1/auth/login"), {
    method: "POST", headers: { "Content-Type": "application/json" }, credentials: "include",
    body: JSON.stringify(body),
  });
  const payload = authSchema.parse(await parseResponse(response));
  accessToken = payload.access_token;
  return payload.user;
}

export async function register(values: RegisterRequest) {
  const response = await fetch(apiPath("/api/v1/auth/register"), {
    method: "POST", headers: { "Content-Type": "application/json" }, credentials: "include",
    body: JSON.stringify(values),
  });
  const payload = authSchema.parse(await parseResponse(response));
  accessToken = payload.access_token;
  return payload.user;
}

export async function authorizedFetch(path: string, init: RequestInit = {}) {
  const token = accessToken ?? (await refreshSession());
  if (!token) throw new Error("Authentication required");
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  return fetch(apiPath(path), { ...init, headers, credentials: "include" });
}

export async function logout() {
  await fetch(apiPath("/api/v1/auth/logout"), { method: "POST", credentials: "include" });
  accessToken = null;
}

export type RegisterRequest = {
  email: string; password: string; display_name: string; locale: "vi" | "en";
  audio_sample_consent: boolean;
};
