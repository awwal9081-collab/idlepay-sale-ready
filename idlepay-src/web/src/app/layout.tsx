import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { AuthProvider } from "@/lib/auth-context";
import Nav from "@/components/Nav";

export const metadata: Metadata = { title: "Idlepay: get paid for bandwidth you don’t use", description: "Share idle bandwidth with vetted partners. You control when and how much." };
export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <AuthProvider>
          {(process.env.NEXT_PUBLIC_AUTH_MODE !== "backend" || process.env.NEXT_PUBLIC_EARNINGS_MODE !== "backend") && (
            <div className="bg-amber-100 py-1 text-center text-sm text-amber-900">Demo mode: some data is simulated and no real money moves.</div>
          )}
          <Nav />
          <main className="mx-auto max-w-4xl px-5 py-8">{children}</main>
          <footer className="mx-auto max-w-4xl px-5 pb-10 text-sm text-slate-600 dark:text-slate-400">
            <a className="underline" href="/privacy">Privacy and your data</a> · <a className="underline" href="/privacy">Do not sell or share my info</a> · <a className="underline" href="/transparency">How payouts work</a>
          </footer>
        </AuthProvider>
      </body>
    </html>
  );
}
