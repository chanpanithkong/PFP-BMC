"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle, BadgeCheck, Beef, Bird, Cat, Dog, Egg, Feather, FileCheck2, Fish, Inbox, Loader2, type LucideIcon, Milk,
  Moon, PawPrint, PiggyBank, Sun,
} from "lucide-react";
import { api, ApiError, formatKHR, formatUSD, loadMedia, type Money, post } from "./api";
import { useSession } from "./session";
import { Badge, Button, cn, Input, Select } from "./ui";

const SPECIES_ICON: Record<string, LucideIcon> = {
  cattle: Beef, buffalo: Beef, pig: PiggyBank, goat: Milk, chicken: Egg, duck: Feather, quail: Egg, dog: Dog, cat: Cat, bird: Bird,
  fish: Fish,
};

export function SpeciesIcon({ species, className }: { species: string; className?: string }) {
  const Icon = SPECIES_ICON[species] ?? PawPrint;
  return <Icon className={className} aria-hidden />;
}

export function Price({ value, big = false, className }: { value: Money; big?: boolean; className?: string }) {
  return (
    <span className={cn("inline-flex flex-wrap items-baseline gap-x-2 tabular-nums", className)}>
      <span className={cn("font-semibold text-foreground", big ? "text-2xl tracking-tight" : "text-base")}>{formatUSD(value.usd)}</span>
      <span className="text-sm text-muted-foreground">{formatKHR(value.khr)}</span>
    </span>
  );
}

export function TrustBadges({ verified, certified }: { verified: boolean; certified: boolean }) {
  const { tr } = useSession();
  return (
    <span className="flex flex-wrap gap-1.5">
      {verified && (
        <Badge tone="emerald">
          <BadgeCheck className="size-3.5" /> {tr("Verified seller")}
        </Badge>
      )}
      {certified && (
        <Badge tone="blue">
          <FileCheck2 className="size-3.5" /> {tr("Documents reviewed")}
        </Badge>
      )}
    </span>
  );
}

/** Photo or video. Public files stream straight from the URL; private ones are fetched with the session token. */
export function Media({
  id, alt, kind = "photo", isPublic = false, className, fallback,
}: {
  id: string | null | undefined;
  alt: string;
  kind?: "photo" | "video";
  isPublic?: boolean;
  className?: string;
  fallback?: React.ReactNode;
}) {
  const { tr } = useSession();
  const [src, setSrc] = useState<string | null>(null);
  const [state, setState] = useState<"loading" | "processing" | "failed">("loading");

  useEffect(() => {
    if (!id || isPublic) return;
    let live = true;
    let url: string | null = null;
    let timer: number | undefined;
    const run = async () => {
      try {
        const out = await loadMedia(id);
        if (out.state === "processing") {
          if (!live) return;
          setState("processing");
          timer = window.setTimeout(run, 2000);
        } else if (live) {
          url = out.url;
          setSrc(url);
        } else URL.revokeObjectURL(out.url);
      } catch {
        if (live) setState("failed");
      }
    };
    void run();
    return () => {
      live = false;
      window.clearTimeout(timer);
      if (url) URL.revokeObjectURL(url);
      setSrc(null);
      setState("loading");
    };
  }, [id, isPublic]);

  if (!id) return <>{fallback}</>;
  const url = isPublic ? `/api/media/${id}` : src;
  if (!url) {
    return (
      <div className={cn("grid place-items-center bg-muted text-xs text-muted-foreground", className)}>
        {state === "failed" ? tr("File not available") : state === "processing" ? tr("Checking file...") : <Loader2 className="size-4 animate-spin" />}
      </div>
    );
  }
  return kind === "video" ? (
    <video src={url} controls muted playsInline preload="metadata" aria-label={alt} className={cn("bg-black", className)} />
  ) : (
    // eslint-disable-next-line @next/next/no-img-element -- private, already resized by the worker
    <img src={url} alt={alt} loading="lazy" className={className} />
  );
}

export function LotPhoto({ lot, className, isPublic = true }: { lot: { photo: string | null; species: string; title: string }; className?: string; isPublic?: boolean }) {
  return (
    <Media
      id={lot.photo}
      alt={lot.title}
      isPublic={isPublic}
      className={cn("object-cover", className)}
      fallback={
        <div className={cn("grid place-items-center bg-gradient-to-br from-accent to-muted text-primary/55", className)}>
          <SpeciesIcon species={lot.species} className="size-10" />
        </div>
      }
    />
  );
}

export function Notice({ tone = "info", children, className }: { tone?: "info" | "warning" | "danger" | "success"; children: React.ReactNode; className?: string }) {
  const tones = {
    info: "border-info/20 bg-info-soft text-info",
    warning: "border-warning/25 bg-warning-soft text-warning",
    danger: "border-danger/20 bg-danger-soft text-danger",
    success: "border-success/20 bg-success-soft text-success",
  };
  return (
    <div role={tone === "danger" ? "alert" : "status"} className={cn("flex gap-2.5 rounded-lg border px-3.5 py-2.5 text-sm khmer-safe", tones[tone], className)}>
      {(tone === "warning" || tone === "danger") && <AlertTriangle className="mt-0.5 size-4 shrink-0" />}
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

export function ErrorNote({ error, className }: { error: string | null; className?: string }) {
  const { tr } = useSession();
  return error ? <Notice tone="danger" className={className}>{tr(error)}</Notice> : null;
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  const { tr } = useSession();
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-14 text-center">
      <Inbox className="size-8 text-muted-foreground/60" aria-hidden />
      <p className="font-medium text-foreground khmer-safe">{tr(title)}</p>
      {children && <div className="text-sm text-muted-foreground khmer-safe">{children}</div>}
    </div>
  );
}

export function Spinner() {
  const { tr } = useSession();
  return (
    <div role="status" className="flex items-center justify-center gap-2 py-14 text-sm text-muted-foreground">
      <Loader2 className="size-4 animate-spin" /> {tr("Loading...")}
    </div>
  );
}

export function Field({ label, hint, children, className }: { label: string; hint?: string; children: React.ReactNode; className?: string }) {
  const { tr } = useSession();
  return (
    <label className={cn("block space-y-1.5", className)}>
      <span className="block text-sm font-medium text-foreground khmer-safe">{tr(label)}</span>
      {children}
      {hint && <span className="block text-xs text-muted-foreground khmer-safe">{tr(hint)}</span>}
    </label>
  );
}

export function LangSwitch() {
  const { lang, setLang } = useSession();
  return (
    <div role="group" aria-label="Language / ភាសា" className="flex h-9 shrink-0 items-center gap-0.5 rounded-full border border-border bg-card p-1 shadow-sm">
      {(["en", "km"] as const).map((l) => (
        <button
          key={l}
          type="button"
          lang={l}
          aria-pressed={lang === l}
          onClick={() => setLang(l)}
          className={cn(
            "h-7 cursor-pointer rounded-full px-2.5 text-xs font-semibold leading-none transition-colors",
            lang === l ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-accent hover:text-foreground"
          )}
        >
          {l === "en" ? "EN" : "ខ្មែរ"}
        </button>
      ))}
    </div>
  );
}

export function ThemeSwitch() {
  const { tr } = useSession();
  const toggle = () => {
    const root = document.documentElement;
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    localStorage.setItem("app.theme", next);
  };
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={tr("Switch light or dark theme")}
      className="grid size-9 shrink-0 cursor-pointer place-items-center rounded-full border border-border bg-card text-muted-foreground shadow-sm hover:bg-accent hover:text-foreground"
    >
      <Moon className="size-4 [[data-theme=dark]_&]:hidden" />
      <Sun className="hidden size-4 [[data-theme=dark]_&]:block" />
    </button>
  );
}

const message = (e: unknown) => (e instanceof ApiError ? e.message : "The request failed");

/** Load data and reload it on demand. Keeps the last good value while a reload runs. */
export function useLoad<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    try {
      setData(await load());
      setError(null);
    } catch (e) {
      setError(message(e));
    }
  }, [load]);
  useEffect(() => {
    void reload();
  }, [reload]);
  return { data, setData, error, reload };
}

/** Run a write once at a time and keep its error for display. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = useCallback(async (work: () => Promise<unknown>): Promise<boolean> => {
    setBusy(true);
    setError(null);
    try {
      await work();
      return true;
    } catch (e) {
      setError(message(e));
      return false;
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, error, setError, run };
}

const DEMO = [
  ["Admin", "+85599000000"],
  ["Seller", "+85599000001"],
  ["Buyer", "+85599000002"],
  ["Moderator", "+85599000003"],
] as const;

/** Phone and one-time code sign-in, used by the storefront and the staff console. */
export function SignIn({ toE164, onDone, demoRoles }: { toE164: (v: string) => string; onDone: () => void; demoRoles: string[] }) {
  const { tr, login, places } = useSession();
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const { busy, error, setError, run } = useAction();
  const full = toE164(phone);
  const validPhone = /^\+855[1-9]\d{7,8}$/.test(full);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sent) {
      if (!validPhone) return setError("Enter a Cambodian phone number, for example 012 345 678.");
      if (await run(() => post("/otp", { phone: full }))) setSent(true);
    } else if (await run(() => login(full, code))) onDone();
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <ErrorNote error={error} />
      {!sent ? (
        <Field label="Phone number">
          <Input type="tel" autoComplete="tel" autoFocus required value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="012 345 678" className="h-11 text-base" />
        </Field>
      ) : (
        <>
          <p className="text-sm text-muted-foreground khmer-safe">{tr("We sent a 6-digit code to {phone}. It is valid for 5 minutes.", { phone: full })}</p>
          <Field label="One-time code">
            <Input
              inputMode="numeric" autoComplete="one-time-code" autoFocus required pattern="\d{6}" maxLength={6} value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
              className="h-11 text-center font-mono text-lg tracking-[0.4em]"
            />
          </Field>
        </>
      )}
      <Button type="submit" size="lg" disabled={busy} className="w-full">
        {busy && <Loader2 className="size-4 animate-spin" />}
        {tr(sent ? "Sign in" : "Send code")}
      </Button>
      {sent && (
        <button
          type="button"
          onClick={() => {
            setSent(false);
            setCode("");
            setError(null);
          }}
          className="w-full cursor-pointer text-center text-sm text-primary hover:underline"
        >
          {tr("Use another number or send a new code")}
        </button>
      )}
      {places?.demo && (
        <div className="rounded-lg border border-dashed border-border p-3">
          <p className="mb-2 text-xs text-muted-foreground khmer-safe">{tr("Demo accounts use the code 123456.")}</p>
          <div className="flex flex-wrap gap-2">
            {DEMO.filter(([role]) => demoRoles.includes(role)).map(([role, number]) => (
              <Button key={role} type="button" variant="outline" size="sm" onClick={() => { setPhone(number); setSent(false); setError(null); }}>
                {tr(role)}
              </Button>
            ))}
          </div>
        </div>
      )}
    </form>
  );
}

interface District {
  en: string;
  km: string;
  communes: { en: string; km: string }[];
}
const districtCache = new Map<string, Promise<District[]>>();

export function useDistricts(province: string) {
  const [state, setState] = useState<{ province: string; rows: District[]; error: string | null }>({ province: "", rows: [], error: null });
  useEffect(() => {
    if (!province) return;
    let live = true;
    let rows = districtCache.get(province);
    if (!rows) {
      rows = api<{ districts: District[] }>(`/places/${encodeURIComponent(province)}`).then((r) => r.districts);
      districtCache.set(province, rows);
    }
    rows.then(
      (r) => live && setState({ province, rows: r, error: null }),
      (e) => {
        districtCache.delete(province);
        if (live) setState({ province, rows: [], error: message(e) });
      }
    );
    return () => {
      live = false;
    };
  }, [province]);
  // Never offer the districts of the province that was chosen before.
  return state.province === province ? state : { rows: [] as District[], error: null };
}

/** District and commune lists. Each follows the choice above it; the value is the English name. */
export function PlaceFields({ province, district, commune, onChange, any = false }: {
  province: string;
  district: string;
  commune: string;
  onChange: (district: string, commune: string) => void;
  any?: boolean;
}) {
  const { tr, lang } = useSession();
  const { rows, error } = useDistricts(province);
  const inside = rows.find((d) => d.en.toLowerCase() === district.toLowerCase());
  return (
    <>
      <ErrorNote error={error} />
      <Field label="District">
        <Select searchable disabled={!rows.length} value={inside?.en ?? ""} onChange={(e) => onChange(e.target.value, "")}>
          <option value="">{tr(!province ? "Choose a province first" : any ? "All districts" : "Choose a district")}</option>
          {rows.map((d) => <option key={d.en} value={d.en}>{d[lang]}</option>)}
        </Select>
      </Field>
      <Field label="Commune">
        <Select searchable disabled={!inside} value={inside?.communes.find((c) => c.en.toLowerCase() === commune.toLowerCase())?.en ?? ""} onChange={(e) => onChange(district, e.target.value)}>
          <option value="">{tr(!inside ? "Choose a district first" : any ? "All communes" : "Choose a commune")}</option>
          {inside?.communes.map((c) => <option key={c.en} value={c.en}>{c[lang]}</option>)}
        </Select>
      </Field>
    </>
  );
}

/** Commune, district and province in the reader's language. */
export function useLotPlace() {
  const { lang, placeName } = useSession();
  return (lot: { province: string; district: string; commune: string; district_km: string; commune_km: string }, short = false) =>
    [...(short ? [] : [lang === "km" ? lot.commune_km : lot.commune]), lang === "km" ? lot.district_km : lot.district, placeName(lot.province)].join(", ");
}
