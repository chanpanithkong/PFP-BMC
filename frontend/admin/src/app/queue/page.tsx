"use client";

import { useCallback, useState } from "react";
import { api, formatTime, type Lot, post } from "@pfe/shared/api";
import { Empty, ErrorNote, Field, LotPhoto, Media, Notice, Price, Spinner, useAction, useLoad } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Badge, Button, Card, cn, Modal, PageHeader } from "@pfe/shared/ui";
import type { Console } from "@/lib";

interface Choice {
  kind: "seller" | "listing";
  id: string;
  title: string;
  action: "approve" | "reject";
  lot?: Lot;
}

function Flag({ flag }: { flag: string }) {
  const { tr } = useSession();
  const [kind, term] = flag.split(":");
  if (!term) return <Badge tone="amber">{tr("High value")}</Badge>;
  return <Badge tone={kind === "restricted" ? "rose" : "amber"}>{tr(kind === "restricted" ? "Restricted term" : "Needs closer review")}: {term}</Badge>;
}

function LotReview({ lot, choose }: { lot: Lot; choose: (action: Choice["action"]) => void }) {
  const { tr, lang, placeName, speciesName } = useSession();
  const facts: [string, string][] = [
    ["Species", speciesName(lot.species)],
    ["Breed", lot.breed],
    ["Quantity", String(lot.quantity)],
    ["Age", tr("{n} months", { n: lot.age })],
    ["Average weight", `${lot.kg} kg`],
    ["Sex", tr(lot.sex)],
    ["Vaccination", lot.vaccine || "-"],
    ["Lineage", lot.lineage || "-"],
    ["Place", `${lot.commune}, ${lot.district}, ${placeName(lot.province)}`],
  ];
  const restricted = lot.flags?.some((f) => f.startsWith("restricted"));
  return (
    <Card className="p-5">
      <div className="flex flex-col gap-5 md:flex-row">
        <div className="shrink-0 space-y-3 md:w-56">
          <LotPhoto lot={lot} isPublic={false} className="aspect-[4/3] w-full rounded-lg" />
          {lot.video && <Media id={lot.video} kind="video" alt={lot.title} className="w-full rounded-lg" />}
        </div>
        <div className="min-w-0 flex-1 space-y-3">
          <div className="flex flex-wrap gap-2">{lot.flags?.map((f) => <Flag key={f} flag={f} />)}</div>
          <h2 className="text-lg font-semibold khmer-safe">{lot.title}</h2>
          <p className="text-sm text-muted-foreground khmer-safe">{lot.seller.name} · {tr(lot.seller_status ?? "")} · {formatTime(lot.created_at, lang)}</p>
          <Price value={lot.lot_price} />
          <dl className="grid gap-x-6 gap-y-1.5 text-sm sm:grid-cols-2">
            {facts.map(([label, value]) => (
              <div key={label} className="flex gap-2"><dt className="shrink-0 text-muted-foreground khmer-safe">{tr(label)}:</dt><dd className="min-w-0 break-words khmer-safe">{value}</dd></div>
            ))}
          </dl>
          {lot.notes && <p className="text-sm whitespace-pre-wrap khmer-safe">{lot.notes}</p>}
          {lot.certificate ? (
            <details className="rounded-lg border border-border p-3">
              <summary className="cursor-pointer text-sm font-medium khmer-safe">{tr("Open the health certificate (private)")}</summary>
              <Media id={lot.certificate} alt={tr("Health certificate")} className="mt-3 min-h-24 w-full rounded-lg" />
            </details>
          ) : (
            <p className="text-sm text-muted-foreground khmer-safe">{tr("No certificate attached")}</p>
          )}
          {lot.seller_status !== "approved" && <Notice tone="warning">{tr("Approve the seller before publishing their lots")}</Notice>}
          {restricted && <Notice tone="danger">{tr("A restricted term prevents publication")}</Notice>}
          <div className="flex flex-wrap gap-2 pt-1">
            <Button onClick={() => choose("approve")} disabled={lot.seller_status !== "approved"}>{tr("Approve")}</Button>
            <Button variant="outline" onClick={() => choose("reject")}>{tr("Reject")}</Button>
          </div>
        </div>
      </div>
    </Card>
  );
}

export default function Queue() {
  const { tr, lang } = useSession();
  const { data, error, reload } = useLoad(useCallback(() => api<Console>("/staff"), []));
  const [tab, setTab] = useState<"listings" | "sellers">("listings");
  const [choice, setChoice] = useState<Choice | null>(null);
  const [reason, setReason] = useState("");
  const [reviewed, setReviewed] = useState(false);
  const [checked, setChecked] = useState(false);
  const { busy, error: failed, setError, run } = useAction();
  if (!data) return error ? <ErrorNote error={error} /> : <Spinner />;
  const choose = (c: Choice) => {
    setReason("");
    setReviewed(false);
    setChecked(false);
    setError(null);
    setChoice(c);
  };
  const { sellers, listings } = data.queue;
  return (
    <>
      <PageHeader title="Review queue" subtitle="Flagged lots come first, then the oldest" />
      <div role="tablist" className="mb-5 flex w-fit gap-1 rounded-lg bg-muted p-1">
        {([["listings", "Lots", listings.length], ["sellers", "Farm profiles", sellers.length]] as const).map(([key, label, n]) => (
          <button key={key} role="tab" type="button" aria-selected={tab === key} onClick={() => setTab(key)}
            className={cn("cursor-pointer rounded-md px-4 py-1.5 text-sm font-medium khmer-safe", tab === key ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}>
            {tr(label)} ({n})
          </button>
        ))}
      </div>
      <div role="tabpanel" className="space-y-4">
        {tab === "listings" && (listings.length ? listings.map((lot) => (
          <LotReview key={lot.id} lot={lot} choose={(action) => choose({ kind: "listing", id: lot.id, title: lot.title, action, lot })} />
        )) : <Card><Empty title="No lots are waiting" /></Card>)}
        {tab === "sellers" && (sellers.length ? sellers.map((s) => (
          <Card key={s.id} className="flex flex-wrap items-center gap-4 p-5">
            <div className="min-w-0 flex-1">
              <p className="font-semibold khmer-safe">{s.name}</p>
              <p className="text-sm break-words text-muted-foreground">{s.phone} · {s.contact}</p>
              <p className="text-xs text-muted-foreground khmer-safe">{tr("Account created")} {formatTime(s.created_at, lang)}</p>
            </div>
            <Button onClick={() => choose({ kind: "seller", id: s.id, title: s.name, action: "approve" })}>{tr("Approve")}</Button>
            <Button variant="outline" onClick={() => choose({ kind: "seller", id: s.id, title: s.name, action: "reject" })}>{tr("Reject")}</Button>
          </Card>
        )) : <Card><Empty title="No profiles are waiting" /></Card>)}
      </div>

      <Modal open={choice !== null} onClose={() => setChoice(null)} title={choice?.action === "approve" ? "Approve" : "Reject"} maxWidth="max-w-md">
        <form className="space-y-4" onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            if (!choice) return;
            await post(`/staff/${choice.kind}/${choice.id}/${choice.action}`, { reason, certificate_reviewed: reviewed });
            setChoice(null);
            await reload();
          });
        }}>
          <p className="font-medium khmer-safe">{choice?.title}</p>
          <ErrorNote error={failed} />
          {choice?.action === "reject" ? (
            <Field label="Reason" hint="The seller sees this text."><textarea required rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          ) : (
            <>
              <label className="flex cursor-pointer items-start gap-2.5 text-sm khmer-safe">
                <input type="checkbox" className="mt-1" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
                {tr(choice?.kind === "seller" ? "I checked that this farm or shop is real." : "I checked the species, photos and text. This is not wildlife, cruelty or fighting.")}
              </label>
              {choice?.lot?.certificate && (
                <label className="flex cursor-pointer items-start gap-2.5 text-sm khmer-safe">
                  <input type="checkbox" className="mt-1" checked={reviewed} onChange={(e) => setReviewed(e.target.checked)} />
                  {tr("I read the certificate. Show the documents reviewed badge.")}
                </label>
              )}
            </>
          )}
          <Button type="submit" variant={choice?.action === "reject" ? "danger" : "primary"} disabled={busy || (choice?.action === "approve" && !checked)}>
            {tr(choice?.action === "approve" ? "Approve" : "Reject")}
          </Button>
        </form>
      </Modal>
    </>
  );
}
