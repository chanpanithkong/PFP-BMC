"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { MessagesSquare, PawPrint, Search, Store, UserRound } from "lucide-react";
import { LangSwitch, ThemeSwitch } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { cn } from "@pfe/shared/ui";

const NAV = [
  { href: "/", label: "Browse", icon: Search },
  { href: "/sell", label: "Sell", icon: Store },
  { href: "/trades", label: "Trades", icon: MessagesSquare },
  { href: "/account", label: "Account", icon: UserRound },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const { tr } = useSession();
  const path = usePathname();
  const active = (href: string) => (href === "/" ? path === "/" || path.startsWith("/lots") : path.startsWith(href));
  return (
    <div className="flex min-h-screen flex-col bg-background">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-card focus:px-4 focus:py-2">
        {tr("Skip to content")}
      </a>
      <header className="sticky top-0 z-30 border-b border-border bg-card/95 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4">
          <Link href="/" className="flex min-w-0 items-center gap-2.5 rounded-lg">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-primary text-primary-foreground">
              <PawPrint className="size-5" aria-hidden />
            </span>
            <span className="truncate font-semibold tracking-tight text-foreground khmer-safe">{tr("Pet & Farm Exchange")}</span>
          </Link>
          <nav aria-label={tr("Main")} className="ml-6 hidden flex-1 gap-1 md:flex">
            {NAV.map((n) => (
              <Link
                key={n.href}
                href={n.href}
                aria-current={active(n.href) ? "page" : undefined}
                className={cn(
                  "flex h-9 items-center gap-2 rounded-lg px-3 text-sm font-medium khmer-safe",
                  active(n.href) ? "bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground"
                )}
              >
                <n.icon className="size-4" aria-hidden /> {tr(n.label)}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <LangSwitch />
            <ThemeSwitch />
          </div>
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-7xl flex-1 px-4 pt-5 pb-28 md:pb-12">{children}</main>
      <nav aria-label={tr("Main")} className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-border bg-card pb-[env(safe-area-inset-bottom)] md:hidden">
        {NAV.map((n) => (
          <Link
            key={n.href}
            href={n.href}
            aria-current={active(n.href) ? "page" : undefined}
            className={cn("flex h-16 flex-col items-center justify-center gap-0.5 text-xs font-medium", active(n.href) ? "text-primary" : "text-muted-foreground")}
          >
            <n.icon className="size-5" aria-hidden /> {tr(n.label)}
          </Link>
        ))}
      </nav>
    </div>
  );
}

/** Pages that need an account show this instead of redirecting, so the visitor keeps their place. */
export function SignInPrompt({ text }: { text: string }) {
  const { tr } = useSession();
  const path = usePathname();
  return (
    <div className="mx-auto max-w-md rounded-xl border border-border bg-card p-8 text-center shadow-sm">
      <p className="mb-5 text-sm text-muted-foreground khmer-safe">{tr(text)}</p>
      <Link href={`/login?next=${encodeURIComponent(path)}`} className="inline-flex h-11 items-center rounded-lg bg-primary px-6 text-sm font-medium text-primary-foreground hover:bg-primary/90 khmer-safe">
        {tr("Sign in with your phone")}
      </Link>
    </div>
  );
}
