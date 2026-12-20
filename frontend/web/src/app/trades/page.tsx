"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, Ban, Flag, Loader2, Paperclip, Send, Star } from "lucide-react";
import { api, ApiError, formatKHR, formatTime, formatUSD, post, type Thread, type ThreadEvent } from "@pfe/shared/api";
import { Empty, ErrorNote, Field, LotPhoto, Media, Notice, Price, Spinner, useAction } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Badge, Button, Card, cn, Input, Modal, PageHeader, statusTone } from "@pfe/shared/ui";
import { SignInPrompt } from "@/components/shell";
import { useLive } from "@/lib/live";

interface Page {
  items: Thread[];
  next_offset: number | null;
}

const native = (amount: unknown, currency: string) => (currency === "KHR" ? formatKHR(amount as string) : formatUSD(amount as string));

function otherName(tr: (s: string) => string, t: Thread) {
  return t.counterparty.name || `${tr("Buyer")} ${t.counterparty.id.slice(0, 4).toUpperCase()}`;
}

function EventRow({ event: e, thread }: { event: ThreadEvent; thread: Thread }) {
  const { tr, lang } = useSession();
  const currency = thread.listing.currency;
  const time = <time dateTime={e.at} className="text-[11px] opacity-70">{formatTime(e.at, lang)}</time>;
  if (e.kind === "message") {
    return (
      <li className={cn("flex", e.mine && "justify-end")}>
        <div className={cn("max-w-[85%] rounded-2xl px-3.5 py-2 text-sm", e.mine ? "rounded-br-md bg-primary text-primary-foreground" : "rounded-bl-md bg-muted text-foreground")}>
          <p className="break-words whitespace-pre-wrap khmer-safe">{e.body.text}</p>
          {time}
        </div>
      </li>
    );
  }
  const who = tr(e.body.by === "staff" ? "Staff" : e.system ? "System" : e.mine ? "You" : "The other party");
  const text: Record<string, string> = {
    offer: tr("{who} offered {amount}", { who, amount: native(e.body.amount, currency) }),
    counter: tr("{who} proposed {amount}", { who, amount: native(e.body.amount, currency) }),
    accepted: tr("{who} accepted. The lot is reserved at {amount}.", { who, amount: native(e.body.amount, currency) }),
    closed: tr(e.body.reason === "declined" ? "{who} declined the offer" : e.body.reason === "lot_reserved" ? "Closed: another buyer reserved this lot" : "Closed: this lot is no longer available", { who }),
    intent: tr("{who} recorded a deposit intent of {amount}. No payment is confirmed.", { who, amount: native(e.body.amount, currency) }),
    receipt: tr("{who} added a deposit receipt. Check your own account before you trust it.", { who }),
    cancelled: tr("{who} cancelled the trade", { who }),
    confirm: tr("{who} confirmed collection", { who }),
    review: tr("{who} rated this trade {rating} of 5", { who, rating: Number(e.body.rating) }),
  };
  return (
    <li className="mx-auto max-w-md text-center text-xs text-muted-foreground khmer-safe">
      <p>{text[e.kind] ?? e.kind}</p>
      {e.kind === "cancelled" && e.body.note && <p className="mt-0.5 break-words text-foreground">“{e.body.note}”</p>}
      {e.kind === "review" && e.body.text && <p className="mt-0.5 text-foreground">“{e.body.text}”</p>}
      {e.kind === "receipt" && <Media id={String(e.body.media)} alt={tr("Deposit receipt")} className="mx-auto my-2 max-h-60 min-h-16 rounded-lg border border-border" />}
      {time}
    </li>
  );
}

function Actions({ thread: t, apply }: { thread: Thread; apply: (t: Thread) => void }) {
  const { tr } = useSession();
  const { busy, error, run } = useAction();
  const [dialog, setDialog] = useState<"counter" | "deposit" | "confirm" | "review" | "cancel" | null>(null);
  const [amount, setAmount] = useState("");
  const [checked, setChecked] = useState(false);
  const [rating, setRating] = useState(0);
  const [note, setNote] = useState("");
  const usd = t.listing.currency === "USD";
  const act = (name: string, body?: unknown) =>
    void run(async () => {
      apply(await post<Thread>(`/offers/${t.id}/${name}`, body));
      setDialog(null);
    });
  const open = (d: typeof dialog) => {
    setAmount("");
    setChecked(false);
    setNote("");
    setDialog(d);
  };
  const confirmed = t.events.some((e) => e.kind === "confirm" && e.mine);
  const collected = t.events.some((e) => e.kind === "confirm");
  const rated = t.events.some((e) => e.kind === "review" && e.mine);
  const amountField = (label: string) => (
    <Field label={`${tr(label)} (${t.listing.currency})`}>
      <Input type="number" required autoFocus min={usd ? "0.01" : "1"} step={usd ? "0.01" : "1"} value={amount} onChange={(e) => setAmount(e.target.value)} className="h-11 text-base" />
    </Field>
  );

  return (
    <div className="space-y-3">
      {!dialog && <ErrorNote error={error} />}
      {t.status === "open" && !t.my_turn && <Notice>{tr("Waiting for the other party to respond.")}</Notice>}
      {t.my_turn && (
        <div className="flex flex-wrap gap-2">
          <Button disabled={busy} onClick={() => act("accept")}>{tr("Accept {amount}", { amount: native(t.amount, t.listing.currency) })}</Button>
          {t.listing.negotiable && <Button variant="outline" disabled={busy} onClick={() => open("counter")}>{tr("Propose another amount")}</Button>}
          <Button variant="ghost" disabled={busy} onClick={() => act("decline")}>{tr("Decline")}</Button>
        </div>
      )}
      {t.disputed && <Notice tone="warning">{tr("This trade is paused while staff review a report")}</Notice>}
      {t.status === "reserved" && (
        <>
          <p className="text-sm text-muted-foreground khmer-safe">{tr("Meet, inspect the animals and documents, then both confirm collection. Pay the other party directly.")}</p>
          <div className="flex flex-wrap gap-2">
            <Button disabled={busy || confirmed || t.disputed} onClick={() => open("confirm")}>{tr(confirmed ? "You confirmed. Waiting for the other party." : "Confirm collection")}</Button>
            {t.i_am === "buyer" && <Button variant="outline" disabled={busy} onClick={() => open("deposit")}>{tr("Record a deposit")}</Button>}
            {!collected && !t.disputed && <Button variant="ghost" disabled={busy} onClick={() => open("cancel")}>{tr("Cancel the trade")}</Button>}
          </div>
          {collected && !t.disputed && <p className="text-xs text-muted-foreground khmer-safe">{tr("If the other party does not answer, report a problem. Staff can cancel the trade.")}</p>}
        </>
      )}
      {t.status === "sold" && !rated && <Button variant="outline" disabled={busy} onClick={() => open("review")}><Star className="size-4" /> {tr("Rate this trade")}</Button>}

      <Modal open={dialog === "counter"} onClose={() => setDialog(null)} title="Propose another amount" maxWidth="max-w-md">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); act("counter", { amount }); }}>
          <ErrorNote error={error} />
          {amountField("Amount for the whole lot")}
          <Button type="submit" disabled={busy}>{tr("Send offer")}</Button>
        </form>
      </Modal>

      <Modal open={dialog === "deposit"} onClose={() => setDialog(null)} title="Record a deposit" maxWidth="max-w-md">
        <div className="space-y-5">
          <ErrorNote error={error} />
          <Notice tone="warning">{tr("This site does not collect, hold or release money. These notes only help both sides remember what was agreed.")}</Notice>
          <form className="space-y-3" onSubmit={(e) => {
            e.preventDefault();
            void run(async () => {
              await post(`/offers/${t.id}/intent`, { amount });
              setDialog(null);
            });
          }}>
            {amountField("Deposit you plan to pay")}
            <Button type="submit" disabled={busy}>{tr("Save deposit intent")}</Button>
          </form>
          <label className="flex cursor-pointer items-center gap-2 border-t border-border pt-4 text-sm font-medium text-primary focus-within:underline hover:underline khmer-safe">
            {busy ? <Loader2 className="size-4 animate-spin" /> : <Paperclip className="size-4" />} {tr("Add a receipt photo (JPEG or PNG, 5 MB)")}
            <input type="file" accept="image/jpeg,image/png" className="sr-only" disabled={busy} onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              const form = new FormData();
              form.append("file", file);
              act("receipt", form);
            }} />
          </label>
        </div>
      </Modal>

      <Modal open={dialog === "confirm"} onClose={() => setDialog(null)} title="Confirm collection" maxWidth="max-w-md">
        <div className="space-y-4">
          <ErrorNote error={error} />
          <label className="flex cursor-pointer items-start gap-2.5 text-sm khmer-safe">
            <input type="checkbox" className="mt-1" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
            {tr("The animals and documents were inspected and the whole lot changed hands.")}
          </label>
          <p className="text-xs text-muted-foreground khmer-safe">{tr("This cannot be undone. The sale completes when both sides confirm.")}</p>
          <Button disabled={!checked || busy} onClick={() => act("confirm")}>{tr("Confirm collection")}</Button>
        </div>
      </Modal>

      <Modal open={dialog === "cancel"} onClose={() => setDialog(null)} title="Cancel the trade" maxWidth="max-w-md">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); act("cancel", { reason: note }); }}>
          <ErrorNote error={error} />
          <Notice tone="warning">{tr("The reservation ends and the lot can go back on sale. Settle any deposit with the other party: this site holds no money.")}</Notice>
          <Field label="Reason (the other party sees it)"><textarea required autoFocus minLength={3} maxLength={500} rows={3} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
          <Button type="submit" variant="danger" disabled={busy}>{tr("Cancel the trade")}</Button>
        </form>
      </Modal>

      <Modal open={dialog === "review"} onClose={() => setDialog(null)} title="Rate this trade" maxWidth="max-w-md">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); act("review", { rating, text: note }); }}>
          <ErrorNote error={error} />
          <div role="radiogroup" aria-label={tr("Rating")} className="flex gap-1">
            {[1, 2, 3, 4, 5].map((n) => (
              <button key={n} type="button" role="radio" aria-checked={rating === n} aria-label={String(n)} onClick={() => setRating(n)} className="cursor-pointer rounded-lg p-1.5 hover:bg-accent">
                <Star className={cn("size-7", n <= rating ? "fill-gold text-gold" : "text-muted-foreground")} />
              </button>
            ))}
          </div>
          <Field label="Comment (optional)"><textarea rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
          <Button type="submit" disabled={!rating || busy}>{tr("Send rating")}</Button>
        </form>
      </Modal>
    </div>
  );
}

function Conversation({ thread: t, apply, reload, back }: { thread: Thread; apply: (t: Thread) => void; reload: () => Promise<void>; back: () => void }) {
  const { tr } = useSession();
  const [text, setText] = useState("");
  const [reporting, setReporting] = useState(false);
  const [reason, setReason] = useState("");
  const chat = useAction();
  const other = useAction();
  const end = useRef<HTMLOListElement>(null);
  useEffect(() => {
    end.current?.scrollTo({ top: end.current.scrollHeight });
  }, [t.id, t.events.length]);

  return (
    <Card className="flex min-w-0 flex-col p-0 lg:h-[calc(100vh-11rem)]">
      <div className="flex items-center gap-3 border-b border-border p-4">
        <button type="button" onClick={back} aria-label={tr("Back to trades")} className="grid size-9 shrink-0 cursor-pointer place-items-center rounded-lg hover:bg-accent lg:hidden"><ArrowLeft className="size-5" /></button>
        <LotPhoto lot={t.listing} isPublic={false} className="size-12 shrink-0 rounded-lg [&>svg]:size-5" />
        <div className="min-w-0 flex-1">
          <Link href={`/lots/${t.listing.id}`} className="block truncate font-semibold hover:text-primary khmer-safe">{t.listing.title}</Link>
          <p className="truncate text-sm text-muted-foreground khmer-safe">{otherName(tr, t)}</p>
        </div>
        <Badge tone={statusTone(t.status)}>{tr(t.status)}</Badge>
      </div>
      <div className="space-y-3 border-b border-border p-4">
        <Price value={t.price} big />
        <Actions key={t.id} thread={t} apply={apply} />
      </div>
      <ol ref={end} aria-label={tr("Conversation")} className="scrollbar-thin min-h-60 flex-1 space-y-3 overflow-y-auto p-4">
        {t.events.map((e) => <EventRow key={e.id} event={e} thread={t} />)}
      </ol>
      <div className="space-y-3 border-t border-border p-4">
        <ErrorNote error={chat.error ?? other.error} />
        {(t.status !== "closed" || t.events.some((e) => e.kind === "cancelled")) && !t.blocked && (
          <form className="flex gap-2" onSubmit={(e) => {
            e.preventDefault();
            void chat.run(async () => {
              apply(await post<Thread>(`/offers/${t.id}/message`, { text }));
              setText("");
            });
          }}>
            <Input required maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} aria-label={tr("Message")} placeholder="Write a message" className="h-11 text-base" />
            <Button type="submit" className="h-11" disabled={chat.busy || !text.trim()} aria-label={tr("Send message")}><Send className="size-4" /></Button>
          </form>
        )}
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" size="sm" disabled={other.busy} onClick={() => void other.run(async () => {
            await api(`/block/${t.counterparty.id}`, { method: t.blocked ? "DELETE" : "POST" });
            await reload();
          })}><Ban className="size-3.5" /> {tr(t.blocked ? "Unblock" : "Block")}</Button>
          <Button variant="ghost" size="sm" onClick={() => setReporting(true)}><Flag className="size-3.5" /> {tr("Report a problem")}</Button>
        </div>
      </div>
      <Modal open={reporting} onClose={() => setReporting(false)} title="Report a problem" maxWidth="max-w-md">
        <form className="space-y-4" onSubmit={(e) => {
          e.preventDefault();
          void other.run(async () => {
            await post(`/report/${t.listing.id}`, { reason });
            setReason("");
            setReporting(false);
            await reload();
          });
        }}>
          <ErrorNote error={other.error} />
          {t.status === "reserved" && <Notice tone="warning">{tr("The trade pauses until staff review your report.")}</Notice>}
          <Field label="What is wrong?"><textarea required minLength={3} maxLength={1000} rows={4} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <Button type="submit" disabled={other.busy}>{tr("Send report")}</Button>
        </form>
      </Modal>
    </Card>
  );
}

function Trades() {
  const { tr } = useSession();
  const router = useRouter();
  const selected = useSearchParams().get("id");
  const [page, setPage] = useState<Page | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    try {
      const first = await api<Page>("/offers");
      // Keep older pages that the user already opened.
      setPage((p) => {
        const fresh = new Set(first.items.map((t) => t.id));
        const older = p?.items.filter((t) => !fresh.has(t.id)) ?? [];
        return { items: [...first.items, ...older], next_offset: older.length ? (p?.next_offset ?? null) : first.next_offset };
      });
      setError(null);
    } catch (e) {
      setError((e as ApiError).message);
    }
  }, []);
  const online = useLive(true, () => void reload());
  useEffect(() => {
    void reload();
  }, [reload]);

  const apply = (t: Thread) => setPage((p) => p && { ...p, items: p.items.map((x) => (x.id === t.id ? t : x)) });
  const current = page?.items.find((t) => t.id === selected);

  return (
    <>
      <div className={cn(current && "hidden lg:block")}>
        <PageHeader title="Trades" subtitle="Your offers, chats and reservations" />
      </div>
      <ErrorNote error={error} className="mb-4" />
      {page && !online && <p role="status" className="mb-3 text-xs text-muted-foreground khmer-safe">{tr("Live updates are connecting. The list refreshes every 15 seconds.")}</p>}
      {!page && !error && <Spinner />}
      {page && !page.items.length && (
        <Card><Empty title="No trades yet"><Link href="/" className="text-primary hover:underline">{tr("Browse lots and make an offer")}</Link></Empty></Card>
      )}
      {page && page.items.length > 0 && (
        <div className="grid gap-5 lg:grid-cols-[20rem_1fr]">
          <ul className={cn("space-y-2", current && "hidden lg:block")}>
            {page.items.map((t) => (
              <li key={t.id}>
                <button type="button" onClick={() => router.push(`/trades?id=${t.id}`, { scroll: false })} aria-current={t.id === selected || undefined}
                  className={cn("w-full cursor-pointer rounded-xl border bg-card p-3.5 text-left shadow-sm hover:border-primary/40", t.id === selected ? "border-primary" : "border-border")}>
                  <span className="flex items-start justify-between gap-2">
                    <span className="line-clamp-2 text-sm font-semibold khmer-safe">{t.listing.title}</span>
                    <Badge tone={statusTone(t.status)}>{tr(t.status)}</Badge>
                  </span>
                  <span className="mt-1.5 flex items-center justify-between gap-2 text-xs text-muted-foreground">
                    <span className="truncate khmer-safe">{otherName(tr, t)}</span>
                    <span className="shrink-0 font-medium text-foreground tabular-nums">{native(t.amount, t.listing.currency)}</span>
                  </span>
                  {t.my_turn && <span className="mt-1.5 block text-xs font-medium text-warning khmer-safe">{tr("Your turn to answer")}</span>}
                </button>
              </li>
            ))}
            {page.next_offset !== null && (
              <li><Button variant="outline" className="w-full" onClick={() => void api<Page>(`/offers?offset=${page.next_offset}`).then((more) => setPage((p) => {
                const seen = new Set(p?.items.map((t) => t.id));
                return { items: [...(p?.items ?? []), ...more.items.filter((t) => !seen.has(t.id))], next_offset: more.next_offset };
              }), (e: ApiError) => setError(e.message))}>{tr("Show more")}</Button></li>
            )}
          </ul>
          {current ? (
            <Conversation thread={current} apply={apply} reload={reload} back={() => router.push("/trades")} />
          ) : (
            <Card className="hidden lg:block"><Empty title="Choose a trade to open its conversation" /></Card>
          )}
        </div>
      )}
    </>
  );
}

export default function TradesPage() {
  const { user, loading, tr } = useSession();
  if (loading) return <Spinner />;
  if (!user) return <SignInPrompt text="Sign in to see your offers and chats." />;
  if (user.role === "moderator" || user.role === "admin") return <Notice>{tr("Staff accounts cannot trade")}</Notice>;
  return (
    <Suspense>
      <Trades />
    </Suspense>
  );
}
