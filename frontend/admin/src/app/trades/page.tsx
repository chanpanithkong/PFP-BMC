"use client";

import { useCallback, useState } from "react";
import { api, formatTime, post } from "@pfe/shared/api";
import { Empty, ErrorNote, Field, Notice, Spinner, useAction, useLoad } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Badge, Button, Card, Modal, PageHeader } from "@pfe/shared/ui";
import type { Console } from "@/lib";

type Trade = Console["reservations"][number];

export default function Trades() {
  const { tr, lang } = useSession();
  const { data, error, reload } = useLoad(useCallback(() => api<Console>("/staff"), []));
  const [item, setItem] = useState<Trade | null>(null);
  const [reason, setReason] = useState("");
  const { busy, error: failed, run } = useAction();
  if (!data) return error ? <ErrorNote error={error} /> : <Spinner />;
  const days = (iso: string) => Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000));
  return (
    <>
      <PageHeader title="Reserved trades" subtitle="Longest waiting first. Contact both parties before you cancel a trade." />
      {!data.reservations.length && <Card><Empty title="No reserved trades" /></Card>}
      <ul className="space-y-3">
        {data.reservations.map((t) => (
          <li key={t.id}>
            <Card className="space-y-4 p-5">
              <div className="flex flex-wrap items-center gap-2">
                <a href={`/lots/${t.listing.id}`} className="font-semibold hover:text-primary khmer-safe">{t.listing.title}</a>
                {t.paused && <Badge tone="rose">{tr("Trade paused")}</Badge>}
              </div>
              <p className="text-sm text-muted-foreground khmer-safe">{tr("Days since reservation: {n}", { n: days(t.since) })} · {formatTime(t.since, lang)}</p>
              <dl className="grid gap-3 sm:grid-cols-2">
                {(["seller", "buyer"] as const).map((role) => (
                  <div key={role} className="rounded-lg border border-border p-3 text-sm">
                    <dt className="text-muted-foreground khmer-safe">{tr(role)}</dt>
                    <dd className="mt-1 space-y-1.5">
                      {t[role].name && <p className="font-medium khmer-safe">{t[role].name}</p>}
                      <p><a href={`tel:${t[role].phone}`} className="tabular-nums hover:text-primary">{t[role].phone}</a></p>
                      <Badge tone={t[role].confirmed ? "emerald" : "slate"}>{tr(t[role].confirmed ? "Collection confirmed" : "Not confirmed yet")}</Badge>
                    </dd>
                  </div>
                ))}
              </dl>
              <Button size="sm" variant="danger" onClick={() => { setReason(""); setItem(t); }}>{tr("Cancel the trade")}</Button>
            </Card>
          </li>
        ))}
      </ul>
      <Modal open={item !== null} onClose={() => setItem(null)} title="Cancel the trade" maxWidth="max-w-md">
        <form className="space-y-4" onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            if (!item) return;
            await post(`/staff/trade/${item.id}/cancel`, { reason });
            setItem(null);
            await reload();
          });
        }}>
          <ErrorNote error={failed} />
          <Notice tone="warning">{tr("Both parties see this reason. The lot returns to the review queue and all reports on this trade close.")}</Notice>
          <Field label="Reason"><textarea required autoFocus rows={3} minLength={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <Button type="submit" variant="danger" disabled={busy}>{tr("Cancel the trade")}</Button>
        </form>
      </Modal>
    </>
  );
}
