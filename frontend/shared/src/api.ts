/** Client for the SRS section 24 contract. The access token lives in memory only; the refresh cookie is HttpOnly. */

export interface Account {
  id: string;
  phone: string;
  name: string;
  contact: string;
  role: "buyer" | "seller" | "moderator" | "admin";
  status: "new" | "pending" | "approved" | "rejected";
  telegram_linked: boolean;
  reason?: string | null;
}

export interface Money {
  usd: string;
  khr: string;
}

export interface Lot {
  id: string;
  status: "pending" | "available" | "reserved" | "sold" | "rejected" | "expired";
  species: string;
  title: string;
  breed: string;
  age: number;
  kg: string;
  sex: string;
  quantity: number;
  vaccine: string;
  lineage: string;
  notes: string;
  price: string;
  currency: "USD" | "KHR";
  negotiable: boolean;
  total: string;
  rate: string;
  unit_price: Money;
  lot_price: Money;
  province: string;
  district: string;
  commune: string;
  district_km: string;
  commune_km: string;
  photo: string | null;
  video: string | null;
  certified: boolean;
  seller: { id: string; name: string; verified: boolean; contact: string | null };
  created_at: string;
  expires_at: string | null;
  blocked?: boolean;
  // Present for the owner and staff only.
  certificate?: string | null;
  flags?: string[];
  reason?: string | null;
  seller_status?: string;
}

export interface ThreadEvent {
  id: string;
  kind: string;
  at: string;
  mine: boolean;
  system: boolean;
  body: Record<string, string | number | boolean | null>;
}

export interface Thread {
  id: string;
  status: "open" | "closed" | "reserved" | "sold";
  amount: string;
  price: Money;
  my_turn: boolean;
  i_am: "buyer" | "seller";
  counterparty: { id: string; name: string; verified: boolean };
  blocked: boolean;
  disputed: boolean;
  listing: Lot;
  events: ThreadEvent[];
}

export interface Place {
  code: string;
  en: string;
  km: string;
}

export interface Places {
  provinces: Place[];
  species: Place[];
  khr_per_usd: string;
  demo: boolean;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string
  ) {
    super(message);
  }
}

const HINT = "pfe.session";
let token: string | null = null;
let refreshing: Promise<Account | null> | null = null;

export const getToken = () => token;

/** A hint only: it avoids a pointless refresh call for guests. It grants nothing. */
export const mayHaveSession = () => typeof window !== "undefined" && localStorage.getItem(HINT) === "1";

interface SessionOut {
  access_token: string;
  account: Account;
}

export function setSession(out: SessionOut | null) {
  token = out?.access_token ?? null;
  if (out) localStorage.setItem(HINT, "1");
  else localStorage.removeItem(HINT);
}

/** Rotate the refresh cookie once, even when several requests or tabs ask at the same time. */
export function refreshSession(): Promise<Account | null> {
  const run = async () => {
    const res = await fetch("/api/refresh", { method: "POST" });
    if (res.ok) {
      const out = (await res.json()) as SessionOut;
      setSession(out);
      return out.account;
    }
    // Keep the session hint when the service is down; drop it only when the session is really over.
    if (res.status === 401) setSession(null);
    return null;
  };
  if (!refreshing) {
    const job: Promise<Account | null> = navigator.locks
      ? navigator.locks.request("pfe-refresh", run).then((account) => account)
      : run();
    refreshing = job.finally(() => {
      refreshing = null;
    });
  }
  return refreshing;
}

function explain(status: number, detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0] as { loc?: (string | number)[]; msg?: string };
    return `${first.loc?.at(-1) ?? ""}: ${first.msg ?? "invalid"}`.replace(/^: /, "");
  }
  return status >= 500 ? "Service temporarily unavailable" : "The request failed";
}

async function send(path: string, init: RequestInit, retry: boolean): Promise<Response> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Check your connection.");
  }
  if (res.status === 401 && retry && mayHaveSession() && (await refreshSession())) return send(path, init, false);
  return res;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await send(path, init, true);
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, explain(res.status, body?.detail));
  return body as T;
}

export const post = <T>(path: string, body?: unknown) =>
  api<T>(path, {
    method: "POST",
    body: body instanceof FormData ? body : body === undefined ? undefined : JSON.stringify(body),
  });

export type MediaState = { state: "ready"; url: string; mime: string } | { state: "processing" };

/** Private files need the bearer token, so they are fetched as blobs. The caller revokes the URL. */
export async function loadMedia(id: string): Promise<MediaState> {
  const res = await send(`/media/${id}`, {}, true);
  if (res.status === 202) return { state: "processing" };
  if (!res.ok) throw new ApiError(res.status, explain(res.status, (await res.json().catch(() => null))?.detail));
  const blob = await res.blob();
  return { state: "ready", url: URL.createObjectURL(blob), mime: blob.type };
}

export function formatUSD(value: number | string | null | undefined): string {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(Number(value ?? 0));
}

export function formatKHR(value: number | string | null | undefined): string {
  return `${new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(Number(value ?? 0))}៛`;
}

/** Local forms such as 012 345 678 become +85512345678. */
export function toE164(input: string): string {
  const digits = input.replace(/[^\d+]/g, "");
  if (digits.startsWith("+")) return digits;
  if (digits.startsWith("855")) return `+${digits}`;
  return `+855${digits.replace(/^0/, "")}`;
}

/** Khmer uses numeric dates: many browsers ship no Khmer month names and would show English ones. */
export function formatTime(iso: string, lang: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    dateStyle: lang === "km" ? "short" : "medium",
    timeStyle: "short",
    timeZone: "Asia/Phnom_Penh",
  }).format(new Date(iso));
}
