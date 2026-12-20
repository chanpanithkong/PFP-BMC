"use client";

import { useCallback } from "react";
import Link from "next/link";
import { BadgeDollarSign, ClipboardCheck, Flag, Store } from "lucide-react";
import { api, formatUSD } from "@pfe/shared/api";
import { ErrorNote, Spinner, useLoad } from "@pfe/shared/bits";
import { TrendChart } from "@pfe/shared/charts";
import { useSession } from "@pfe/shared/session";
import { Badge, PageHeader, Section, StatCard, statusTone } from "@pfe/shared/ui";
import type { Console } from "@/lib";

const LOT_STATES = ["pending", "available", "reserved", "sold", "rejected", "expired"];

export default function Overview() {
  const { tr, user } = useSession();
  const { data, error } = useLoad(useCallback(() => api<Console>("/staff"), []));
  if (!data) return error ? <ErrorNote error={error} /> : <Spinner />;
  const c = data.counts;
  const waiting = (c.listings.pending ?? 0) + (c.sellers.pending ?? 0);
  return (
    <>
      <PageHeader title="Overview" subtitle="Marketplace activity and work that needs a person" />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Link href="/queue" className="rounded-xl"><StatCard label={tr("Waiting for review")} value={waiting} icon={<ClipboardCheck />} accent="warning" /></Link>
        <Link href="/reports" className="rounded-xl"><StatCard label={tr("Open reports")} value={data.reports.length} icon={<Flag />} accent="danger" /></Link>
        <StatCard label={tr("Lots for sale")} value={c.listings.available ?? 0} icon={<Store />} accent="emerald" />
        <StatCard label={tr("Sold value (USD equivalent)")} value={formatUSD(c.sold_usd)} subvalue={tr("Lots sold: {n}", { n: c.sold_lots })} icon={<BadgeDollarSign />} accent="gold" />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_18rem]">
        <Section title={tr("Last 30 days")}>
          <TrendChart data={c.trend.map((d) => ({ ...d, day: d.day.slice(5) }))} series={[{ key: "submitted", label: tr("Lots submitted") }, { key: "sold", label: tr("Lots sold") }]} />
        </Section>
        <Section title={tr("Lots by state")}>
          <ul className="space-y-2.5 text-sm">
            {LOT_STATES.map((s) => (
              <li key={s} className="flex items-center justify-between"><Badge tone={statusTone(s)}>{tr(s)}</Badge><span className="font-semibold tabular-nums">{c.listings[s] ?? 0}</span></li>
            ))}
          </ul>
        </Section>
      </div>
      {user?.role === "admin" && (
        <p className="mt-6 text-sm text-muted-foreground khmer-safe">
          {tr("Accounts")}: {["buyer", "seller", "moderator", "admin"].map((r) => `${tr(r)} ${c.accounts[r] ?? 0}`).join(" · ")}
        </p>
      )}
    </>
  );
}
