"use client";

import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { toE164 } from "@pfe/shared/api";
import { SignIn } from "@pfe/shared/bits";
import { useSession } from "@pfe/shared/session";
import { Card } from "@pfe/shared/ui";

function Login() {
  const { tr } = useSession();
  const router = useRouter();
  const next = useSearchParams().get("next") ?? "/";
  // Follow local paths only, so a crafted link cannot send people to another site.
  const safe = /^\/(?![/\\])/.test(next) ? next : "/";
  return (
    <div className="mx-auto max-w-md pt-6">
      <h1 className="text-2xl font-semibold tracking-tight text-foreground khmer-safe">{tr("Sign in")}</h1>
      <p className="mt-1 mb-6 text-sm text-muted-foreground khmer-safe">{tr("New here? The same steps create your account.")}</p>
      <Card className="p-6">
        <SignIn toE164={toE164} demoRoles={["Seller", "Buyer"]} onDone={() => router.replace(safe)} />
      </Card>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <Login />
    </Suspense>
  );
}
