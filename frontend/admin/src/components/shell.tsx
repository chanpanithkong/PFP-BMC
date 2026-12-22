"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Ban, ClipboardCheck, ExternalLink, Flag, Handshake, LayoutDashboard, LogOut, Menu, PawPrint, ScrollText, Users, X } from "lucide-react";
import { LangSwitch, Spinner, ThemeSwitch } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Button, Card, cn } from "@pfe/shared/ui";

const NAV = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/queue", label: "Review queue", icon: ClipboardCheck },
  { href: "/reports", label: "Reports", icon: Flag },
  { href: "/trades", label: "Reserved trades", icon: Handshake },
  { href: "/rules", label: "Restricted terms", icon: Ban },
  { href: "/accounts", label: "Staff access", icon: Users, admin: true },
  { href: "/audit", label: "Audit log", icon: ScrollText },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const { user, loading, tr, logout } = useSession();
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const staff = user?.role === "admin" || user?.role === "moderator";

  useEffect(() => setOpen(false), [path]);
  useEffect(() => {
    if (!loading && !user && path !== "/login") router.replace("/login");
  }, [loading, user, path, router]);

  if (path === "/login") return <>{children}</>;
  if (loading || !user) return <Spinner />;
  if (!staff) {
    return (
      <Card className="mx-auto mt-24 max-w-md space-y-5 p-8 text-center">
        <p className="khmer-safe">{tr("This console is for staff only.")}</p>
        <div className="flex justify-center gap-3">
          <a href="/" className="inline-flex h-9 items-center rounded-lg border border-input px-4 text-sm font-medium hover:bg-accent khmer-safe">{tr("Open the marketplace")}</a>
          <Button onClick={() => void logout()}>{tr("Sign out")}</Button>
        </div>
      </Card>
    );
  }

  const items = NAV.filter((n) => !n.admin || user.role === "admin");
  return (
    <div className="flex min-h-screen bg-sidebar">
      {open && <div className="fixed inset-0 z-40 bg-black/50 lg:hidden" onClick={() => setOpen(false)} aria-hidden />}
      <aside
        id="sidebar"
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground lg:sticky lg:top-0 lg:h-screen lg:border-r-0",
          !open && "max-lg:hidden"
        )}
      >
        <div className="flex h-16 items-center gap-3 border-b border-sidebar-border px-4">
          <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-primary text-primary-foreground"><PawPrint className="size-5" aria-hidden /></span>
          <span className="min-w-0 flex-1 leading-tight">
            <span className="block truncate text-sm font-semibold text-foreground khmer-safe">{tr("Pet & Farm Exchange")}</span>
            <span className="block text-xs text-muted-foreground khmer-safe">{tr("Staff console")}</span>
          </span>
          <button type="button" onClick={() => setOpen(false)} aria-label={tr("Close menu")} className="cursor-pointer rounded-lg p-1.5 hover:bg-sidebar-accent lg:hidden"><X className="size-5" /></button>
        </div>
        <nav aria-label={tr("Main")} className="flex-1 space-y-1 overflow-y-auto p-3">
          {items.map((n) => {
            const active = n.href === "/" ? path === "/" : path.startsWith(n.href);
            return (
              <Link key={n.href} href={n.href} aria-current={active ? "page" : undefined}
                className={cn("flex min-h-10 items-center gap-3 rounded-lg px-3 text-sm khmer-safe hover:bg-sidebar-accent", active && "bg-card font-medium text-foreground shadow-sm ring-1 ring-sidebar-border hover:bg-card")}>
                <n.icon className={cn("size-[18px] shrink-0 text-muted-foreground", active && "text-primary")} aria-hidden /> {tr(n.label)}
              </Link>
            );
          })}
        </nav>
        <div className="space-y-2 border-t border-sidebar-border p-3">
          <div className="rounded-lg border border-sidebar-border bg-background/70 px-3 py-2">
            <p className="truncate text-sm font-semibold text-foreground khmer-safe">{user.name || user.phone}</p>
            <p className="text-xs text-muted-foreground khmer-safe">{tr(user.role)}</p>
          </div>
          <button type="button" onClick={() => void logout()} className="flex h-9 w-full cursor-pointer items-center gap-3 rounded-lg px-3 text-sm hover:bg-sidebar-accent khmer-safe">
            <LogOut className="size-4 text-muted-foreground" aria-hidden /> {tr("Sign out")}
          </button>
        </div>
      </aside>
      <div className="min-w-0 flex-1 lg:py-2 lg:pr-2">
        <div className="flex min-h-full flex-col bg-background lg:rounded-xl lg:border lg:border-border lg:shadow-sm">
          <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-border bg-background/95 px-4 backdrop-blur lg:rounded-t-xl">
            <button type="button" onClick={() => setOpen(true)} aria-label={tr("Open menu")} aria-expanded={open} aria-controls="sidebar" className="grid size-9 cursor-pointer place-items-center rounded-lg hover:bg-accent lg:hidden"><Menu className="size-5" /></button>
            <a href="/" className="ml-auto flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm text-muted-foreground hover:text-foreground khmer-safe">
              <ExternalLink className="size-4" aria-hidden /> <span className="max-sm:sr-only">{tr("Open the marketplace")}</span>
            </a>
            <LangSwitch />
            <ThemeSwitch />
          </header>
          <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 lg:px-8">{children}</main>
        </div>
      </div>
    </div>
  );
}
