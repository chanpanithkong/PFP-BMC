"use client";

import { useCallback, useEffect, useState } from "react";
import { api, post } from "@pfe/shared/api";
import { ErrorNote, Notice, Spinner, useAction, useLoad } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Badge, Button, Card, Input, Modal, PageHeader } from "@pfe/shared/ui";

interface Row {
  id: string;
  phone: string;
  name: string;
  role: string;
  status: string;
}

export default function Accounts() {
  const { tr, user } = useSession();
  const [typed, setTyped] = useState("");
  const [q, setQ] = useState("");
  useEffect(() => {
    const timer = window.setTimeout(() => setQ(typed), 300);
    return () => window.clearTimeout(timer);
  }, [typed]);
  const { data, error, reload } = useLoad(useCallback(() => api<{ items: Row[] }>(`/staff/accounts?q=${encodeURIComponent(q)}`), [q]));
  const [target, setTarget] = useState<Row | null>(null);
  const { busy, error: failed, run } = useAction();
  const action = target?.role === "moderator" ? "demote" : "promote";
  return (
    <>
      <PageHeader title="Staff access" subtitle="Only administrators can give or remove moderator access" />
      <Input type="search" value={typed} onChange={(e) => setTyped(e.target.value)} aria-label={tr("Search accounts")} placeholder="Search by phone or name" className="mb-4 h-11 max-w-md" />
      <ErrorNote error={error} />
      {!data && !error && <Spinner />}
      {data && (
        <Card className="divide-y divide-border p-0">
          {!data.items.length && <p className="p-5 text-sm text-muted-foreground khmer-safe">{tr("No accounts found")}</p>}
          {data.items.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5">
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium khmer-safe">{a.name || "-"}</p>
                <p className="font-mono text-sm text-muted-foreground">{a.phone}</p>
              </div>
              <Badge tone={a.role === "admin" ? "indigo" : a.role === "moderator" ? "blue" : "slate"}>{tr(a.role)}</Badge>
              {a.id !== user?.id && a.role !== "admin" && (
                <Button size="sm" variant="outline" onClick={() => setTarget(a)}>{tr(a.role === "moderator" ? "Remove access" : "Make moderator")}</Button>
              )}
            </div>
          ))}
        </Card>
      )}
      <Modal open={target !== null} onClose={() => setTarget(null)} title={action === "promote" ? "Make moderator" : "Remove access"} maxWidth="max-w-md">
        <div className="space-y-4">
          <p className="font-medium">{target?.name} {target?.phone}</p>
          <ErrorNote error={failed} />
          {action === "promote" && <Notice tone="warning">{tr("A moderator can read certificates, phone numbers of sellers in review, and reports. They can no longer trade.")}</Notice>}
          <Button variant={action === "promote" ? "primary" : "danger"} disabled={busy} onClick={() => void run(async () => {
            await post(`/staff/account/${target?.id}/${action}`);
            setTarget(null);
            await reload();
          })}>{tr(action === "promote" ? "Make moderator" : "Remove access")}</Button>
        </div>
      </Modal>
    </>
  );
}
