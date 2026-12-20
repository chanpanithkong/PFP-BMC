"use client";

import { useCallback, useState } from "react";
import { Plus, X } from "lucide-react";
import { api, formatTime, post } from "@pfe/shared/api";
import { ErrorNote, Field, Notice, Spinner, useAction, useLoad } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Button, Card, Input, Modal, PageHeader, Section } from "@pfe/shared/ui";
import type { Console } from "@/lib";

export default function Rules() {
  const { tr, lang, user } = useSession();
  const { data, error, reload } = useLoad(useCallback(() => api<Console>("/staff"), []));
  const [text, setText] = useState("");
  const [done, setDone] = useState<number | null>(null);
  const [removing, setRemoving] = useState<{ id: string; text: string } | null>(null);
  const { busy, error: failed, run } = useAction();
  if (!data) return error ? <ErrorNote error={error} /> : <Spinner />;
  const admin = user?.role === "admin";
  return (
    <>
      <PageHeader title="Restricted terms" subtitle="A lot that contains one of these terms cannot be published" />
      <Notice tone="warning" className="mb-5">{tr("The built-in list is an example. Local experts must approve the species policy before launch.")}</Notice>
      {admin && (
        <Card className="mb-6 p-5">
          <form className="flex flex-col gap-3 sm:flex-row sm:items-end" onSubmit={(e) => {
            e.preventDefault();
            void run(async () => {
              const out = await post<{ requeued: number }>("/rules", { text });
              setText("");
              setDone(out.requeued);
              await reload();
            });
          }}>
            <Field label="New restricted term" className="flex-1"><Input required minLength={3} maxLength={80} value={text} onChange={(e) => setText(e.target.value)} /></Field>
            <Button type="submit" disabled={busy}><Plus className="size-4" /> {tr("Add term")}</Button>
          </form>
          <p className="mt-2 text-xs text-muted-foreground khmer-safe">{tr("Published lots that match go back to the review queue at once.")}</p>
          <ErrorNote error={failed} className="mt-3" />
          {done !== null && !failed && <Notice tone="success" className="mt-3">{tr("Term added. {n} lots went back to review.", { n: done })}</Notice>}
        </Card>
      )}
      <Section title={tr("Added by administrators")}>
        {!data.rules.custom.length && <p className="text-sm text-muted-foreground khmer-safe">{tr("None yet")}</p>}
        <ul className="divide-y divide-border">
          {data.rules.custom.map((r) => (
            <li key={r.id} className="flex items-center gap-3 py-2.5 text-sm">
              <span className="min-w-0 flex-1 font-medium break-words khmer-safe">{r.text}</span>
              <span className="text-xs text-muted-foreground">{formatTime(r.at, lang)}</span>
              {admin && <Button size="sm" variant="ghost" aria-label={tr("Remove {text}", { text: r.text })} onClick={() => setRemoving(r)}><X className="size-4" /></Button>}
            </li>
          ))}
        </ul>
      </Section>
      <Section title={tr("Built in")} className="mt-6">
        <p className="flex flex-wrap gap-2">
          {data.rules.built_in.map((t) => <span key={t} className="rounded-md border border-border bg-muted px-2 py-0.5 text-xs khmer-safe">{t}</span>)}
        </p>
      </Section>
      <Modal open={removing !== null} onClose={() => setRemoving(null)} title="Remove this term?" maxWidth="max-w-md">
        <div className="space-y-4">
          <p className="text-sm khmer-safe">{tr("Lots that contain “{text}” can be published again after review.", { text: removing?.text ?? "" })}</p>
          <ErrorNote error={failed} />
          <Button variant="danger" disabled={busy} onClick={() => void run(async () => {
            await post(`/staff/rule/${removing?.id}/remove`);
            setRemoving(null);
            await reload();
          })}>{tr("Remove term")}</Button>
        </div>
      </Modal>
    </>
  );
}
