"use client";

import { use, useCallback, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Ban, Flag, MapPin, UserRound } from "lucide-react";
import { api, type Lot, post, type Thread } from "@pfe/shared/api";
import { Empty, ErrorNote, Field, LotPhoto, Media, Notice, Price, Spinner, TrustBadges, useAction, useLoad } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Badge, Button, Card, Input, Modal, statusTone } from "@pfe/shared/ui";

function OfferBox({ lot }: { lot: Lot }) {
  const { tr, user } = useSession();
  const router = useRouter();
  const [amount, setAmount] = useState(lot.total);
  const { busy, error, run } = useAction();

  if (!user) {
    return (
      <Link href={`/login?next=/lots/${lot.id}`} className="flex h-12 items-center justify-center rounded-lg bg-primary text-sm font-medium text-primary-foreground hover:bg-primary/90 khmer-safe">
        {tr("Sign in to make an offer")}
      </Link>
    );
  }
  if (user.id === lot.seller.id) return <Notice>{tr("This is your lot.")}</Notice>;
  if (user.role === "moderator" || user.role === "admin") return <Notice>{tr("Staff accounts cannot trade")}</Notice>;
  if (lot.blocked) return <Notice tone="warning">{tr("You blocked this seller.")}</Notice>;
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const offer = await post<Thread>(`/listings/${lot.id}/offers`, { amount: lot.negotiable ? amount : lot.total });
      router.push(`/trades?id=${offer.id}`);
    });
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      <ErrorNote error={error} />
      {lot.negotiable && (
        <Field label={lot.currency === "USD" ? "Your offer for the whole lot (USD)" : "Your offer for the whole lot (KHR)"}>
          <Input type="number" required min={lot.currency === "USD" ? "0.01" : "1"} step={lot.currency === "USD" ? "0.01" : "1"} value={amount} onChange={(e) => setAmount(e.target.value)} className="h-11 text-base" />
        </Field>
      )}
      <Button type="submit" size="lg" disabled={busy} className="w-full">
        {tr(lot.negotiable ? "Send offer" : "Offer the full price")}
      </Button>
      <p className="text-xs text-muted-foreground khmer-safe">{tr("An offer opens a chat with the seller. You pay nothing here.")}</p>
    </form>
  );
}

export default function LotPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { tr, placeName, speciesName, user, loading } = useSession();
  // Wait for the session: participants may open a lot that is no longer public.
  const load = useCallback(() => (loading ? new Promise<Lot>(() => undefined) : api<Lot>(`/listings/${id}`)), [id, loading]);
  const { data: lot, error, reload } = useLoad(load);
  const [reporting, setReporting] = useState(false);
  const [reason, setReason] = useState("");
  const [sent, setSent] = useState<"plain" | "paused" | null>(null);
  const report = useAction();
  const block = useAction();

  if (error) {
    return (
      <Card>
        <Empty title={error}>
          <Link href="/" className="text-primary hover:underline">{tr("Back to all lots")}</Link>
        </Empty>
      </Card>
    );
  }
  if (!lot) return <Spinner />;
  const isPublic = lot.status === "available";
  const facts: [string, string][] = [
    ["Species", speciesName(lot.species)],
    ["Breed", lot.breed],
    ["Age", tr("{n} months", { n: lot.age })],
    ["Average weight", `${lot.kg} kg`],
    ["Sex", tr(lot.sex)],
    ["Quantity", String(lot.quantity)],
    ["Vaccination", lot.vaccine || "-"],
    ["Lineage", lot.lineage || "-"],
  ];
  return (
    <>
      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="min-w-0 space-y-5">
          <div className="overflow-hidden rounded-xl border border-border bg-card">
            <LotPhoto lot={lot} isPublic={isPublic} className="aspect-[4/3] max-h-[30rem] w-full" />
          </div>
          {lot.video && <Media id={lot.video} kind="video" isPublic={isPublic} alt={lot.title} className="aspect-video w-full rounded-xl" />}
          <div>
            <div className="mb-2 flex flex-wrap items-center gap-2">
              {!isPublic && <Badge tone={statusTone(lot.status)}>{tr(lot.status)}</Badge>}
              <TrustBadges verified={lot.seller.verified} certified={lot.certified} />
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-foreground khmer-safe">{lot.title}</h1>
            <p className="mt-1.5 flex items-start gap-1.5 text-sm text-muted-foreground khmer-safe">
              <MapPin className="mt-1 size-4 shrink-0" aria-hidden /> {lot.commune}, {lot.district}, {placeName(lot.province)}
            </p>
          </div>
          <Card className="p-5">
            <dl className="grid gap-x-8 gap-y-3 text-sm sm:grid-cols-2">
              {facts.map(([label, value]) => (
                <div key={label} className="flex justify-between gap-4 border-b border-border pb-2">
                  <dt className="text-muted-foreground khmer-safe">{tr(label)}</dt>
                  <dd className="text-right font-medium break-words text-foreground khmer-safe">{value}</dd>
                </div>
              ))}
            </dl>
            {lot.notes && <p className="mt-4 text-sm whitespace-pre-wrap text-foreground khmer-safe">{lot.notes}</p>}
          </Card>
        </div>

        <aside className="space-y-4 lg:sticky lg:top-20 lg:self-start">
          <Card className="space-y-4 p-5">
            <div>
              <p className="text-sm text-muted-foreground khmer-safe">{tr("Whole lot: {n} {species}", { n: lot.quantity, species: speciesName(lot.species) })}</p>
              <Price big value={lot.lot_price} />
              <p className="mt-1 text-sm text-muted-foreground khmer-safe">{tr("Per animal")}: <Price value={lot.unit_price} className="[&>span]:text-sm" /></p>
              <p className="mt-2 text-xs text-muted-foreground khmer-safe">
                {tr("Seller's price is in {currency}. Converted at {rate} KHR per USD.", { currency: lot.currency, rate: Number(lot.rate) })}
              </p>
            </div>
            <Badge tone={lot.negotiable ? "amber" : "slate"}>{tr(lot.negotiable ? "Offers welcome" : "Fixed price")}</Badge>
            {isPublic && <OfferBox lot={lot} />}
          </Card>
          <Card className="space-y-3 p-5">
            <p className="flex items-center gap-2 font-medium text-foreground khmer-safe"><UserRound className="size-4 text-muted-foreground" aria-hidden /> {lot.seller.name}</p>
            {lot.seller.contact && <p className="text-sm break-words text-muted-foreground">{lot.seller.contact}</p>}
            {user && user.id !== lot.seller.id && (
              <div className="flex flex-wrap gap-2">
                <Button variant="outline" size="sm" onClick={() => setReporting(true)}><Flag className="size-3.5" /> {tr("Report")}</Button>
                {user.role !== "admin" && user.role !== "moderator" && (
                  <Button variant="outline" size="sm" disabled={block.busy} onClick={() => void block.run(async () => {
                    await api(`/block/${lot.seller.id}`, { method: lot.blocked ? "DELETE" : "POST" });
                    await reload();
                  })}>
                    <Ban className="size-3.5" /> {tr(lot.blocked ? "Unblock" : "Block")}
                  </Button>
                )}
              </div>
            )}
            <ErrorNote error={block.error} />
          </Card>
          <Notice tone="warning">
            {tr("The document badge means staff read the papers. It does not prove that an animal is healthy. Inspect before you pay.")}
          </Notice>
        </aside>
      </div>

      <Modal open={reporting} onClose={() => { setReporting(false); setSent(null); }} title="Report this lot" maxWidth="max-w-md">
        {sent ? (
          <Notice tone="success">{tr(sent === "paused" ? "Staff will review this. The trade is paused until then." : "Thank you. Staff will review this report.")}</Notice>
        ) : (
          <form className="space-y-4" onSubmit={(e) => {
            e.preventDefault();
            void report.run(async () => {
              const out = await post<{ paused: boolean }>(`/report/${lot.id}`, { reason });
              setSent(out.paused ? "paused" : "plain");
              setReason("");
            });
          }}>
            <ErrorNote error={report.error} />
            <Field label="What is wrong?" hint="For example wildlife, cruelty, fighting or a false health claim.">
              <textarea required minLength={3} maxLength={1000} rows={4} value={reason} onChange={(e) => setReason(e.target.value)} />
            </Field>
            <Button type="submit" disabled={report.busy}>{tr("Send report")}</Button>
          </form>
        )}
      </Modal>
    </>
  );
}
