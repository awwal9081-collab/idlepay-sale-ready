"use client";
import Link from "next/link";
import { useAuth } from "@/lib/auth-context";

export default function Nav() {
  const { status, role, logout } = useAuth();
  return (
    <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/90 backdrop-blur dark:border-slate-700 dark:bg-slate-900/90">
      <nav className="mx-auto flex max-w-4xl flex-wrap items-center gap-4 px-5 py-3" aria-label="Main">
        <Link href="/" className="mr-auto text-xl font-extrabold text-emerald-700 dark:text-emerald-400">Idlepay</Link>
        <Link href="/transparency" className="muted hover:underline">Transparency</Link>
        {status === "authed" && (<>
          <Link href="/dashboard" className="muted hover:underline">Dashboard</Link>
          <Link href="/payouts" className="muted hover:underline">Payouts</Link>
          {role === "admin" && <Link href="/admin/payouts" className="muted hover:underline">Admin</Link>}
          <button className="btn btn-o" onClick={logout}>Log out</button>
        </>)}
        {status === "anon" && (<>
          <Link href="/login" className="btn btn-o">Log in</Link>
          <Link href="/signup" className="btn">Sign up</Link>
        </>)}
      </nav>
    </header>
  );
}
