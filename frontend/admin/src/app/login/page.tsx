"use client";

import { useRouter } from "next/navigation";
import { PawPrint } from "lucide-react";
import { toE164 } from "@pfe/shared/api";
import { LangSwitch, SignIn } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Card } from "@pfe/shared/ui";

export default function LoginPage() {
  const { tr } = useSession();
  const router = useRouter();
  return (
    <main className="grid min-h-screen place-items-center bg-sidebar p-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary text-primary-foreground"><PawPrint className="size-5" aria-hidden /></span>
          <h1 className="flex-1 text-lg leading-tight font-semibold khmer-safe">{tr("Staff console")}</h1>
          <LangSwitch />
        </div>
        <Card className="p-6"><SignIn toE164={toE164} demoRoles={["Admin", "Moderator"]} onDone={() => router.replace("/")} /></Card>
      </div>
    </main>
  );
}
