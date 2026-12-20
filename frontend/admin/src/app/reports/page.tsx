"use client";

import { useCallback, useState } from "react";
import { api, formatTime, post } from "@pfe/shared/api";
import { Empty, ErrorNote, Field, Notice, Spinner, useAction, useLoad } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Badge, Button, Card, Modal, PageHeader, statusTone } from "@pfe/shared/ui";
import type { Console } from "@/lib";

type Report = Console["reports"][number];

export default function Reports() {
  const { tr, lang } = useSession();
  const { data, error, reload } = useLoad(useCallback(() => api<Console>("/staff"), []));
  const [item, setItem] = useState<{ report: Report; action: "resolve" | "remove" | "cancel" } | null>(null);
  const [reason, setReason] = useState("");
  const { busy, error: failed, run } = useAction();
  const title = item?.action === "remove" ? "Remove the lot" : item?.action === "cancel" ? "Cancel the trade" : "Close report";
  if (!data) return error ? <ErrorNote error={error} /> : <Spinner />;
  return (
    <>
      <PageHeader title="Reports" subtitle="Only staff can see who reported a lot and why" />
      {!data.reports.length && <Card><Empty title="No open reports" /></Card>}
      <ul className="space-y-3">
        {data.reports.map((r) => (
          <li key={r.id}>
            <Card className="space-y-3 p-5">
              <div className="flex flex-wrap items-center gap-2">
                <a href={`/lots/${r.listing.id}`} className="font-semibold hover:text-primary khmer-safe">{r.listing.title}</a>
                <Badge tone={statusTone(r.listing.status)}>{tr(r.listing.status)}</Badge>
                {r.dispute && <Badge tone="rose">{tr("Trade paused")}</Badge>}
              </div>
              <p className="text-sm whitespace-pre-wrap khmer-safe">{r.reason}</p>
              <p className="text-xs text-muted-foreground khmer-safe">{r.reporter.name || r.reporter.id.slice(0, 8)} · {formatTime(r.at, lang)}</p>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" onClick={() => { setReason(""); setItem({ report: r, action: "resolve" }); }}>{tr("Close report")}</Button>
                {r.dispute && r.listing.status === "reserved" && (
                  <Button size="sm" variant="danger" onClick={() => { setReason(""); setItem({ report: r, action: "cancel" }); }}>{tr("Cancel the trade")}</Button>
                )}
                {(r.listing.status === "available" || r.listing.status === "pending") && (
                  <Button size="sm" variant="danger" onClick={() => { setReason(""); setItem({ report: r, action: "remove" }); }}>{tr("Remove the lot")}</Button>
                )}
              </div>
            </Card>
          </li>
        ))}
      </ul>
      <Modal open={item !== null} onClose={() => setItem(null)} title={title} maxWidth="max-w-md">
        <form className="space-y-4" onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            if (!item) return;
            if (item.action === "remove") await post(`/staff/listing/${item.report.listing.id}/reject`, { reason });
            await post(`/staff/report/${item.report.id}/${item.action === "cancel" ? "cancel" : "resolve"}`, { reason });
            setItem(null);
            await reload();
          });
        }}>
          <ErrorNote error={failed} />
          {item?.action === "cancel" && <Notice tone="warning">{tr("Both parties see this reason. The lot returns to the review queue and all reports on this trade close.")}</Notice>}
          {item?.report.dispute && item.action === "resolve" && <Notice tone="warning">{tr("Closing this report lets both parties confirm the trade again.")}</Notice>}
          {item?.action === "remove" && <Notice tone="warning">{tr("The seller sees this reason. Open offers close.")}</Notice>}
          <Field label="Reason"><textarea required rows={3} minLength={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <Button type="submit" variant={item?.action === "resolve" ? "primary" : "danger"} disabled={busy}>{tr(title)}</Button>
        </form>
      </Modal>
    </>
  );
}
