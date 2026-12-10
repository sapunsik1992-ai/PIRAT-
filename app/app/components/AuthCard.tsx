import Link from "next/link";
import type { ReactNode } from "react";

export const authInputClassName =
  "w-full rounded-xl border border-white/10 bg-slate-950 px-4 py-3 text-white outline-none transition focus:border-cyan-400";

export function AuthCard({
  eyebrow,
  title,
  description,
  children,
}: {
  eyebrow: string;
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <main className="flex flex-1 items-center justify-center bg-slate-950 px-4 py-12 text-white">
      <section className="w-full max-w-lg rounded-3xl border border-white/10 bg-slate-900 p-6 shadow-2xl shadow-cyan-950/20 sm:p-8">
        <Link href="/" className="text-xs font-semibold uppercase tracking-[0.3em] text-cyan-300">
          Pirat
        </Link>
        <p className="mt-8 text-xs uppercase tracking-[0.25em] text-cyan-300">{eyebrow}</p>
        <h1 className="mt-2 text-3xl font-bold">{title}</h1>
        <p className="mt-3 text-sm leading-6 text-slate-400">{description}</p>
        <div className="mt-7">{children}</div>
      </section>
    </main>
  );
}
