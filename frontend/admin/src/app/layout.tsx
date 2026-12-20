import type { Metadata, Viewport } from "next";
import "@pfe/shared/globals.css";
import { fontClass, prefsScript } from "@pfe/shared/fonts";
import { SessionProvider } from "@pfe/shared/session";
import { Shell } from "@/components/shell";

export const metadata: Metadata = { title: "Staff console · Pet & Farm Exchange", robots: { index: false } };
export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={fontClass} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: prefsScript }} />
      </head>
      <body className="font-sans">
        <SessionProvider>
          <Shell>{children}</Shell>
        </SessionProvider>
      </body>
    </html>
  );
}
