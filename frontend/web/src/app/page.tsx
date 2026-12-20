"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Loader2, MapPin, Search, SlidersHorizontal } from "lucide-react";
import { api, ApiError, type Lot } from "@pfe/shared/api";
import { Empty, ErrorNote, Field, LotPhoto, Price, SpeciesIcon, TrustBadges } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Button, Card, cn, Input, Select } from "@pfe/shared/ui";

interface Page {
  items: Lot[];
  next_offset: number | null;
}

const KEYS = ["q", "species", "province", "district", "commune", "low", "high", "verified", "certified"] as const;
type Filters = Record<(typeof KEYS)[number], string>;

function LotCard({ lot }: { lot: Lot }) {
  const { tr, placeName, speciesName } = useSession();
  return (
    <Link href={`/lots/${lot.id}`} className="group flex flex-col overflow-hidden rounded-xl border border-border bg-card shadow-sm transition-colors hover:border-primary/40">
      <LotPhoto lot={lot} className="aspect-[4/3] w-full" />
      <div className="flex flex-1 flex-col gap-2 p-4">
        <TrustBadges verified={lot.seller.verified} certified={lot.certified} />
        <h2 className="line-clamp-2 font-semibold text-foreground group-hover:text-primary khmer-safe">{lot.title}</h2>
        <p className="flex items-start gap-1.5 text-sm text-muted-foreground khmer-safe">
          <MapPin className="mt-1 size-3.5 shrink-0" aria-hidden />
          <span>{lot.district}, {placeName(lot.province)}</span>
        </p>
        <div className="mt-auto border-t border-border pt-3">
          <Price value={lot.lot_price} />
          <p className="mt-0.5 text-xs text-muted-foreground khmer-safe">
            {tr("Whole lot: {n} {species}", { n: lot.quantity, species: speciesName(lot.species) })}
            {" · "}
            {tr("{price} each", { price: `$${lot.unit_price.usd}` })}
          </p>
        </div>
      </div>
    </Link>
  );
}

function Browse() {
  const { tr, places, lang } = useSession();
  const router = useRouter();
  const params = useSearchParams();
  const query = params.toString();
  const [filters, setFilters] = useState<Filters>(() => Object.fromEntries(KEYS.map((k) => [k, params.get(k) ?? ""])) as Filters);
  const [page, setPage] = useState<Page | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const [open, setOpen] = useState(false);

  const set = (key: keyof Filters, value: string) => setFilters((f) => ({ ...f, [key]: value }));

  // Typing settles first, then the address bar becomes the single source of the search.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      const next = new URLSearchParams(KEYS.filter((k) => filters[k].trim()).map((k) => [k, filters[k].trim()])).toString();
      if (next !== query) router.replace(next ? `/?${next}` : "/", { scroll: false });
    }, 300);
    return () => window.clearTimeout(timer);
  }, [filters, query, router]);

  useEffect(() => {
    let live = true;
    api<Page>(`/listings?${query}`).then(
      (p) => live && (setPage(p), setError(null)),
      (e: ApiError) => live && setError(e.message)
    );
    return () => {
      live = false;
    };
  }, [query]);

  const loadMore = async () => {
    setMore(true);
    try {
      const next = await api<Page>(`/listings?${query}${query ? "&" : ""}offset=${page?.next_offset}`);
      setPage((p) => ({ items: [...(p?.items ?? []), ...next.items], next_offset: next.next_offset }));
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setMore(false);
    }
  };

  const active = KEYS.filter((k) => k !== "q" && k !== "species" && filters[k]).length;
  return (
    <>
      <section className="mb-5">
        <h1 className="text-2xl font-semibold tracking-tight text-foreground md:text-3xl khmer-safe">{tr("Animals for sale across Cambodia")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-muted-foreground khmer-safe">{tr("Every lot is checked by staff before it appears. Inspect the animals and documents yourself before you pay.")}</p>
      </section>

      <div className="flex gap-2">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input type="search" maxLength={100} value={filters.q} onChange={(e) => set("q", e.target.value)} aria-label={tr("Search lots")} placeholder="Search in Khmer or English" className="h-11 pl-10 text-base" />
        </div>
        <Button variant="outline" className="h-11 lg:hidden" aria-expanded={open} onClick={() => setOpen(!open)}>
          <SlidersHorizontal className="size-4" />
          <span className="khmer-safe">{tr("Filters")}</span>
          {active > 0 && <span className="rounded-full bg-primary px-1.5 text-xs text-primary-foreground">{active}</span>}
        </Button>
      </div>

      <div role="group" aria-label={tr("Species")} className="scrollbar-thin -mx-4 my-4 flex gap-2 overflow-x-auto px-4 py-1">
        {places?.species.map((s) => (
          <button
            key={s.code}
            type="button"
            aria-pressed={filters.species === s.code}
            onClick={() => set("species", filters.species === s.code ? "" : s.code)}
            className={cn(
              "flex h-10 shrink-0 cursor-pointer items-center gap-2 rounded-full border px-4 text-sm font-medium khmer-safe",
              filters.species === s.code ? "border-primary bg-primary text-primary-foreground" : "border-border bg-card text-foreground hover:border-primary/40 hover:bg-accent"
            )}
          >
            <SpeciesIcon species={s.code} className="size-4" /> {s[lang]}
          </button>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-[15rem_1fr]">
        <aside className={cn("space-y-4 lg:block", !open && "hidden")}>
          <Card className="space-y-4 p-4">
            <Field label="Province">
              <Select searchable value={filters.province} onChange={(e) => set("province", e.target.value)}>
                <option value="">{tr("All provinces")}</option>
                {places?.provinces.map((p) => <option key={p.code} value={p.code}>{p[lang]}</option>)}
              </Select>
            </Field>
            <Field label="District"><Input maxLength={80} value={filters.district} onChange={(e) => set("district", e.target.value)} /></Field>
            <Field label="Commune"><Input maxLength={80} value={filters.commune} onChange={(e) => set("commune", e.target.value)} /></Field>
            <fieldset>
              <legend className="mb-1.5 text-sm font-medium khmer-safe">{tr("Whole lot price (USD)")}</legend>
              <div className="flex items-center gap-2">
                <Input type="number" min={0} inputMode="decimal" aria-label={tr("Lowest price")} placeholder="Min" value={filters.low} onChange={(e) => set("low", e.target.value)} />
                <span className="text-muted-foreground">–</span>
                <Input type="number" min={0} inputMode="decimal" aria-label={tr("Highest price")} placeholder="Max" value={filters.high} onChange={(e) => set("high", e.target.value)} />
              </div>
            </fieldset>
            {(["verified", "certified"] as const).map((k) => (
              <label key={k} className="flex cursor-pointer items-center gap-2.5 text-sm khmer-safe">
                <input type="checkbox" checked={filters[k] === "true"} onChange={(e) => set(k, e.target.checked ? "true" : "")} />
                {tr(k === "verified" ? "Verified seller" : "Documents reviewed")}
              </label>
            ))}
            {(active > 0 || filters.species || filters.q) && (
              <Button variant="ghost" size="sm" className="w-full" onClick={() => setFilters(Object.fromEntries(KEYS.map((k) => [k, ""])) as Filters)}>
                {tr("Clear all")}
              </Button>
            )}
          </Card>
        </aside>

        <section aria-live="polite" aria-busy={!page && !error}>
          <ErrorNote error={error} className="mb-4" />
          {!page && !error && (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {Array.from({ length: 6 }, (_, i) => <div key={i} className="h-80 animate-pulse rounded-xl border border-border bg-muted" />)}
            </div>
          )}
          {page && !page.items.length && (
            <Card><Empty title="No lots match your search">{tr("Try another province or remove a filter.")}</Empty></Card>
          )}
          {page && page.items.length > 0 && (
            <>
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {page.items.map((lot) => <LotCard key={lot.id} lot={lot} />)}
              </div>
              {page.next_offset !== null && (
                <div className="mt-6 text-center">
                  <Button variant="outline" size="lg" disabled={more} onClick={() => void loadMore()}>
                    {more && <Loader2 className="size-4 animate-spin" />} {tr("Show more")}
                  </Button>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </>
  );
}

export default function Home() {
  return (
    <Suspense>
      <Browse />
    </Suspense>
  );
}
