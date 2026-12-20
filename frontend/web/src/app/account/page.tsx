"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { LogOut } from "lucide-react";
import { Spinner } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Badge, Button, Card, PageHeader, statusTone } from "@pfe/shared/ui";
import { SignInPrompt } from "@/components/shell";

export default function AccountPage() {
  const { user, loading, tr, logout } = useSession();
  const router = useRouter();
  if (loading) return <Spinner />;
  if (!user) return <SignInPrompt text="Sign in to see your account." />;
  const rows: [string, React.ReactNode][] = [
    ["Phone number", <span key="p" className="font-mono">{user.phone}</span>],
    ["Name", user.name || "-"],
    ["Role", tr(user.role)],
    ["Farm verification", <Badge key="s" tone={statusTone(user.status)}>{tr(user.status === "new" ? "not submitted" : user.status)}</Badge>],
    ["Telegram notices", tr(user.telegram_linked ? "Linked" : "Not linked")],
  ];
  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader title="Account" subtitle="Buyers and sellers never see your phone number." />
      <Card className="divide-y divide-border p-0">
        {rows.map(([label, value]) => (
          <div key={label} className="flex items-center justify-between gap-4 px-5 py-3.5 text-sm">
            <span className="text-muted-foreground khmer-safe">{tr(label)}</span>
            <span className="text-right font-medium text-foreground khmer-safe">{value}</span>
          </div>
        ))}
      </Card>
      <div className="mt-5 flex flex-wrap gap-3">
        {(user.role === "buyer" || user.role === "seller") && (
          <Link href="/sell" className="inline-flex h-9 items-center rounded-lg border border-input bg-card px-4 text-sm font-medium shadow-sm hover:bg-accent khmer-safe">
            {tr("Farm profile and lots")}
          </Link>
        )}
        <Button variant="outline" onClick={() => void logout().then(() => router.push("/"))}>
          <LogOut className="size-4" /> {tr("Sign out")}
        </Button>
      </div>
    </div>
  );
}
