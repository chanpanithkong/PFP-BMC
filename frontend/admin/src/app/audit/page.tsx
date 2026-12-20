"use client";

import { useCallback, useState } from "react";
import { api, ApiError, formatTime } from "@pfe/shared/api";
import { ErrorNote, Spinner, useLoad } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Badge, Button, Card, PageHeader, statusTone } from "@pfe/shared/ui";

interface Page {
  items: { id: string; at: string; actor: { id: string; name: string; role: string } | null; target: string; kind: string; state: string | null; detail: string | null }[];
  next_offset: number | null;
}

export default function Audit() {
  const { tr, lang } = useSession();
  const { data, setData, error } = useLoad(useCallback(() => api<Page>("/staff/events"), []));
  const [failed, setFailed] = useState<string | null>(null);
  if (!data) return error ? <ErrorNote error={error} /> : <Spinner />;
  return (
    <>
      <PageHeader title="Audit log" subtitle="Every state change. Private messages and amounts are not shown." />
      <ErrorNote error={failed} className="mb-4" />
      <Card className="overflow-x-auto p-0">
        <table className="w-full min-w-[44rem] text-left text-sm">
          <thead className="border-b border-border bg-muted/50 text-xs text-muted-foreground">
            <tr>{["Time", "Who", "Action", "Result", "Record"].map((h) => <th key={h} scope="col" className="px-4 py-3 font-medium khmer-safe">{tr(h)}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data.items.map((e) => (
              <tr key={e.id}>
                <td className="px-4 py-2.5 whitespace-nowrap text-muted-foreground"><time dateTime={e.at} title={e.at}>{formatTime(e.at, lang)}</time></td>
                <td className="px-4 py-2.5 khmer-safe">{e.actor ? e.actor.name || `${tr(e.actor.role)} ${e.actor.id.slice(0, 4).toUpperCase()}` : tr("System")}</td>
                <td className="px-4 py-2.5 khmer-safe">{tr(`event.${e.kind}`)}{e.detail && <span className="block max-w-xs truncate text-xs text-muted-foreground">{tr(e.detail)}</span>}</td>
                <td className="px-4 py-2.5">{e.state && <Badge tone={statusTone(e.state)}>{tr(e.state)}</Badge>}</td>
                <td className="px-4 py-2.5 font-mono text-xs text-muted-foreground">{e.target.slice(0, 8)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {data.next_offset !== null && (
        <div className="mt-4 text-center">
          <Button variant="outline" onClick={() => void api<Page>(`/staff/events?offset=${data.next_offset}`).then(
            (more) => setData({ items: [...data.items, ...more.items.filter((m) => !data.items.some((x) => x.id === m.id))], next_offset: more.next_offset }),
            (e: ApiError) => setFailed(e.message)
          )}>{tr("Show more")}</Button>
        </div>
      )}
    </>
  );
}
