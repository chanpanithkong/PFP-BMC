"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { Plus } from "lucide-react";
import { api, formatTime, type Lot, post } from "@pfe/shared/api";
import { Empty, ErrorNote, Field, LotPhoto, Notice, Price, Spinner, useAction, useLoad } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Badge, Button, Card, Input, Modal, PageHeader, statusTone } from "@pfe/shared/ui";
import { SignInPrompt } from "@/components/shell";

function ProfileForm() {
  const { tr, user, reload } = useSession();
  const [name, setName] = useState(user?.name ?? "");
  const [contact, setContact] = useState(user?.contact ?? "");
  const { busy, error, run } = useAction();
  return (
    <Card className="mx-auto max-w-xl p-6">
      <h2 className="text-lg font-semibold khmer-safe">{tr("Farm or shop profile")}</h2>
      <p className="mt-1 mb-5 text-sm text-muted-foreground khmer-safe">{tr("Staff check each profile. After approval your lots show the verified seller badge.")}</p>
      {user?.status === "rejected" && (
        <Notice tone="danger" className="mb-4">{tr("Your profile was not approved.")} {user.reason}</Notice>
      )}
      <form className="space-y-4" onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          await post("/profile", { name, contact });
          await reload();
        });
      }}>
        <ErrorNote error={error} />
        <Field label="Farm, shop or seller name"><Input required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} className="h-11" /></Field>
        <Field label="Contact for buyers" hint="A phone, Telegram or Facebook page. It appears only on lots where you choose to show it.">
          <Input required maxLength={200} value={contact} onChange={(e) => setContact(e.target.value)} className="h-11" />
        </Field>
        <Button type="submit" size="lg" disabled={busy} className="w-full">{tr("Send for review")}</Button>
      </form>
    </Card>
  );
}

function flagText(tr: (s: string) => string, flag: string): string {
  const [kind, term] = flag.split(":");
  return term ? `${tr(kind === "restricted" ? "Restricted term" : "Needs closer review")}: ${term}` : tr("High value");
}

function Lots() {
  const { tr, lang, user } = useSession();
  const load = useCallback(() => api<{ items: Lot[] }>("/listings/mine"), []);
  const { data, error, reload } = useLoad(load);
  const [ending, setEnding] = useState<Lot | null>(null);
  const action = useAction();
  return (
    <>
      {user?.status === "pending" && <Notice className="mb-5">{tr("Staff are checking your profile. You can prepare lots now. They appear after both are approved.")}</Notice>}
      <ErrorNote error={error} />
      {!data && !error && <Spinner />}
      {data && !data.items.length && <Card><Empty title="You have no lots yet">{tr("Add your first lot to start selling.")}</Empty></Card>}
      <ul className="space-y-3">
        {data?.items.map((lot) => (
          <li key={lot.id}>
            <Card className="flex flex-col gap-4 p-4 sm:flex-row">
              <LotPhoto lot={lot} isPublic={false} className="h-36 w-full shrink-0 rounded-lg sm:size-28" />
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={statusTone(lot.status)}>{tr(lot.status)}</Badge>
                  {lot.status === "available" && lot.expires_at && (
                    <span className="text-xs text-muted-foreground khmer-safe">{tr("Until {time}", { time: formatTime(lot.expires_at, lang) })}</span>
                  )}
                </div>
                <Link href={`/lots/${lot.id}`} className="block font-semibold text-foreground hover:text-primary khmer-safe">{lot.title}</Link>
                <Price value={lot.lot_price} />
                {lot.status === "pending" && lot.flags?.some((f) => f.startsWith("restricted")) && (
                  <Notice tone="danger">{tr("This lot cannot be published.")} {lot.flags.filter((f) => f.startsWith("restricted")).map((f) => flagText(tr, f)).join(", ")}</Notice>
                )}
                {lot.status === "rejected" && <Notice tone="danger">{tr("Staff rejected this lot.")} {lot.reason}</Notice>}
              </div>
              {(lot.status === "pending" || lot.status === "available") && (
                <Button variant="outline" size="sm" className="self-start" onClick={() => setEnding(lot)}>{tr("Withdraw")}</Button>
              )}
            </Card>
          </li>
        ))}
      </ul>
      <Modal open={ending !== null} onClose={() => setEnding(null)} title="Withdraw this lot?" maxWidth="max-w-md">
        <div className="space-y-4">
          <ErrorNote error={action.error} />
          <p className="text-sm khmer-safe">{tr("The lot leaves the marketplace and open offers close. This cannot be undone.")}</p>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setEnding(null)}>{tr("Keep it")}</Button>
            <Button variant="danger" disabled={action.busy} onClick={() => void action.run(async () => {
              await post(`/listings/${ending?.id}/withdraw`);
              setEnding(null);
              await reload();
            })}>{tr("Withdraw")}</Button>
          </div>
        </div>
      </Modal>
    </>
  );
}

export default function SellPage() {
  const { tr, user, loading } = useSession();
  if (loading) return <Spinner />;
  if (!user) return <SignInPrompt text="Sign in to sell animals." />;
  if (user.role === "moderator" || user.role === "admin") return <Notice>{tr("Staff accounts cannot trade")}</Notice>;
  const ready = user.status === "pending" || user.status === "approved";
  return (
    <>
      <PageHeader
        title="Sell"
        subtitle="Your farm profile and lots"
        action={ready && (
          <Link href="/sell/new" className="inline-flex h-10 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground hover:bg-primary/90 khmer-safe">
            <Plus className="size-4" /> {tr("New lot")}
          </Link>
        )}
      />
      {ready ? <Lots /> : <ProfileForm />}
    </>
  );
}
