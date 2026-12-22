"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Check, Loader2, Upload, X } from "lucide-react";
import { ApiError, formatKHR, formatUSD, loadMedia, post } from "@pfe/shared/api";
import { ErrorNote, Field, Media, Notice, PlaceFields, Spinner, useAction, useDistricts } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Button, Card, cn, Input, PageHeader, Select } from "@pfe/shared/ui";
import { SignInPrompt } from "@/components/shell";

const STEPS = ["Animals", "Price and place", "Photo and papers", "Check and send"];

const BLANK = {
  title: "", species: "", breed: "", age: "", kg: "", sex: "mixed", quantity: "1", vaccine: "", lineage: "", notes: "",
  contact: "chat", price: "", currency: "USD", negotiable: false, province: "", district: "", commune: "",
  photo: null as string | null, video: null as string | null, certificate: null as string | null,
};
type Draft = typeof BLANK;
type FileKind = "photo" | "video" | "certificate";

function FileField({ kind, label, hint, value, onChange }: { kind: FileKind; label: string; hint: string; value: string | null; onChange: (id: string | null) => void }) {
  const { tr } = useSession();
  const { busy, error, run } = useAction();

  const upload = (file: File) =>
    run(async () => {
      const form = new FormData();
      form.append("file", file);
      form.append("kind", kind);
      const { id } = await post<{ id: string }>("/upload", form);
      // Wait for the inspected copy so that a refused file is reported here and not after submission.
      for (let i = 0; i < 90; i++) {
        const out = await loadMedia(id);
        if (out.state === "ready") {
          URL.revokeObjectURL(out.url);
          onChange(id);
          return;
        }
        await new Promise((r) => setTimeout(r, 1000));
      }
      throw new ApiError(0, "The file is still being checked. Try again in a minute.");
    });

  return (
    <div className="space-y-2">
      <p className="text-sm font-medium khmer-safe">{tr(label)}</p>
      <p className="text-xs text-muted-foreground khmer-safe">{tr(hint)}</p>
      <ErrorNote error={error} />
      {value ? (
        <div className="relative w-fit">
          <Media id={value} kind={kind === "video" ? "video" : "photo"} alt={tr(label)} className="max-h-48 rounded-lg border border-border" />
          <Button size="sm" variant="outline" className="absolute top-2 right-2" onClick={() => onChange(null)} aria-label={tr("Remove file")}><X className="size-4" /></Button>
        </div>
      ) : (
        <label className={cn("flex h-28 cursor-pointer flex-col items-center justify-center gap-1.5 rounded-lg border-2 border-dashed border-input text-sm text-muted-foreground focus-within:border-ring hover:bg-accent khmer-safe", busy && "pointer-events-none opacity-70")}>
          {busy ? <Loader2 className="size-5 animate-spin" /> : <Upload className="size-5" />}
          {tr(busy ? "Checking file..." : "Choose a file")}
          <input type="file" className="sr-only" accept={kind === "video" ? "video/mp4" : "image/jpeg,image/png"} disabled={busy} onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) void upload(file);
          }} />
        </label>
      )}
    </div>
  );
}

function Wizard() {
  const { tr, places, lang, placeName, speciesName } = useSession();
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [d, setD] = useState<Draft>(BLANK);
  const { busy, error, setError, run } = useAction();
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setD((x) => ({ ...x, [key]: value }));
  const text = (key: "title" | "breed" | "age" | "kg" | "quantity" | "vaccine" | "lineage" | "price") => ({
    value: d[key],
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => set(key, e.target.value),
  });

  // Display estimate only. The server calculates and stores the real totals.
  const rate = Number(places?.khr_per_usd ?? 0);
  const total = Number(d.price || 0) * Number(d.quantity || 0);
  const usd = d.currency === "USD" ? total : rate ? total / rate : 0;
  const khr = d.currency === "KHR" ? total : total * rate;

  const next = (e: React.FormEvent) => {
    e.preventDefault();
    window.scrollTo({ top: 0 }); // the next step or the error is at the top
    if (step === 0 && !d.species) return setError("Choose a species");
    if (step === 1 && !d.province) return setError("Choose a province");
    if (step === 1 && !d.district) return setError("Choose a district");
    if (step === 1 && !d.commune) return setError("Choose a commune");
    setError(null);
    if (step < 3) return setStep(step + 1);
    void run(async () => {
      await post("/listings", { ...d, age: Number(d.age), quantity: Number(d.quantity) });
      router.push("/sell");
    });
  };

  const district = useDistricts(d.province).rows.find((x) => x.en === d.district);
  const commune = district?.communes.find((x) => x.en === d.commune);
  const summary: [string, string][] = [
    ["Title", d.title],
    ["Species", speciesName(d.species)],
    ["Breed", d.breed],
    ["Quantity", d.quantity],
    ["Age", tr("{n} months", { n: d.age })],
    ["Average weight", `${d.kg} kg`],
    ["Place", [commune?.[lang] ?? d.commune, district?.[lang] ?? d.district, placeName(d.province)].join(", ")],
    ["Whole lot price", `${formatUSD(usd)} / ${formatKHR(khr)}`],
    ["Price type", tr(d.negotiable ? "Offers welcome" : "Fixed price")],
  ];

  return (
    <form onSubmit={next} className="mx-auto max-w-2xl">
      <PageHeader title="New lot" subtitle="A lot is sold as a whole to one buyer" />
      <ol className="mb-5 grid grid-cols-4 gap-2">
        {STEPS.map((label, i) => (
          <li key={label} aria-current={i === step ? "step" : undefined} className="min-w-0">
            <div className={cn("mb-2 h-1.5 rounded-full", i <= step ? "bg-primary" : "bg-muted")} />
            <span className={cn("flex items-start gap-1 text-xs khmer-safe", i === step ? "font-semibold text-foreground" : "text-muted-foreground")}>
              {i < step && <Check className="mt-1 size-3 shrink-0" aria-hidden />} {tr(label)}
            </span>
          </li>
        ))}
      </ol>
      <Card className="space-y-5 p-5 sm:p-6">
        <ErrorNote error={error} />
        {step === 0 && (
          <>
            <Field label="Title" hint="Write it in Khmer, English or both. Buyers can search either."><Input required minLength={3} maxLength={120} {...text("title")} className="h-11" /></Field>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label="Species">
                <Select value={d.species} onChange={(e) => set("species", e.target.value)}>
                  <option value="">{tr("Choose a species")}</option>
                  {places?.species.map((s) => <option key={s.code} value={s.code}>{s[lang]}</option>)}
                </Select>
              </Field>
              <Field label="Breed"><Input required maxLength={80} {...text("breed")} /></Field>
              <Field label="Number of animals"><Input type="number" required min={1} max={100000} step={1} {...text("quantity")} /></Field>
              <Field label="Sex">
                <Select value={d.sex} onChange={(e) => set("sex", e.target.value)}>
                  {["male", "female", "mixed", "unknown"].map((s) => <option key={s} value={s}>{tr(s)}</option>)}
                </Select>
              </Field>
              <Field label="Age in months"><Input type="number" required min={0} max={600} step={1} {...text("age")} /></Field>
              <Field label="Average weight in kg"><Input type="number" required min="0.01" max={5000} step="0.01" {...text("kg")} /></Field>
            </div>
            <Field label="Vaccination" hint="Which vaccines and when. Leave empty if none."><Input maxLength={500} {...text("vaccine")} /></Field>
            <Field label="Lineage"><Input maxLength={500} {...text("lineage")} /></Field>
            <Field label="Other details"><textarea rows={4} maxLength={2000} value={d.notes} onChange={(e) => set("notes", e.target.value)} /></Field>
          </>
        )}
        {step === 1 && (
          <>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label="Currency">
                <Select value={d.currency} onChange={(e) => set("currency", e.target.value)}>
                  <option value="USD">USD ($)</option>
                  <option value="KHR">KHR (៛)</option>
                </Select>
              </Field>
              <Field label="Price of one animal">
                <Input type="number" required min={d.currency === "USD" ? "0.01" : "1"} step={d.currency === "USD" ? "0.01" : "1"} {...text("price")} />
              </Field>
            </div>
            <div className="rounded-lg bg-accent px-4 py-3 text-sm text-accent-foreground khmer-safe">
              {tr("Whole lot price")}: <strong className="tabular-nums">{formatUSD(usd)}</strong> · <span className="tabular-nums">{formatKHR(khr)}</span>
            </div>
            <label className="flex cursor-pointer items-center gap-2.5 text-sm khmer-safe">
              <input type="checkbox" checked={d.negotiable} onChange={(e) => set("negotiable", e.target.checked)} /> {tr("Accept offers below or above this price")}
            </label>
            <Field label="Province">
              <Select searchable value={d.province} onChange={(e) => setD((x) => ({ ...x, province: e.target.value, district: "", commune: "" }))}>
                <option value="">{tr("Choose a province")}</option>
                {places?.provinces.map((p) => <option key={p.code} value={p.code}>{p[lang]}</option>)}
              </Select>
            </Field>
            <div className="grid gap-5 sm:grid-cols-2">
              <PlaceFields province={d.province} district={d.district} commune={d.commune} onChange={(district, commune) => setD((x) => ({ ...x, district, commune }))} />
            </div>
            <fieldset className="space-y-2">
              <legend className="mb-1 text-sm font-medium khmer-safe">{tr("How can buyers reach you?")}</legend>
              {[["chat", "Chat on this site only"], ["public", "Also show my profile contact on this lot"]].map(([value, label]) => (
                <label key={value} className="flex cursor-pointer items-center gap-2.5 text-sm khmer-safe">
                  <input type="radio" name="contact" checked={d.contact === value} onChange={() => set("contact", value)} /> {tr(label)}
                </label>
              ))}
            </fieldset>
          </>
        )}
        {step === 2 && (
          <>
            <FileField kind="photo" label="Photo" hint="JPEG or PNG up to 5 MB. The place recorded by your phone is removed." value={d.photo} onChange={(v) => set("photo", v)} />
            <FileField kind="video" label="Video" hint="MP4 up to 25 MB. We keep the first 60 seconds without sound." value={d.video} onChange={(v) => set("video", v)} />
            <FileField kind="certificate" label="Health certificate" hint="JPEG or PNG up to 5 MB. Only staff can see it." value={d.certificate} onChange={(v) => set("certificate", v)} />
          </>
        )}
        {step === 3 && (
          <>
            <dl className="divide-y divide-border text-sm">
              {summary.map(([label, value]) => (
                <div key={label} className="flex justify-between gap-6 py-2.5">
                  <dt className="text-muted-foreground khmer-safe">{tr(label)}</dt>
                  <dd className="min-w-0 text-right font-medium break-words khmer-safe">{value}</dd>
                </div>
              ))}
            </dl>
            <Notice>{tr("Staff review every lot before it appears. Wildlife, cruelty, fighting and false health claims are refused.")}</Notice>
          </>
        )}
        <div className="flex justify-between gap-3 border-t border-border pt-5">
          <Button type="button" variant="outline" onClick={() => (step ? setStep(step - 1) : router.push("/sell"))}>{tr(step ? "Back" : "Cancel")}</Button>
          <Button type="submit" disabled={busy}>{busy && <Loader2 className="size-4 animate-spin" />}{tr(step < 3 ? "Continue" : "Send for review")}</Button>
        </div>
      </Card>
    </form>
  );
}

export default function NewLotPage() {
  const { user, loading, tr } = useSession();
  if (loading) return <Spinner />;
  if (!user) return <SignInPrompt text="Sign in to sell animals." />;
  if (user.role !== "seller" || user.status === "rejected") return <Notice>{tr("Submit a farm profile before listing animals")}</Notice>;
  return <Wizard />;
}
