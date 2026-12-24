"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import Logo from "./Logo";

const LINKS = [
  ["/#how", "How it works"],
  ["/agents", "Agent marketplace"],
  ["/agents/register", "Register an agent"],
] as const;

export default function SiteNav() {
  const path = usePathname();
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 64);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);

  return (
    <header className="pointer-events-none fixed inset-x-0 top-0 z-50 px-4">
      <div
        className={`pointer-events-auto mx-auto flex items-center justify-between gap-6 transition-all duration-300 ease-out ${
          scrolled
            ? "mt-3 max-w-5xl rounded-2xl border border-line bg-ink-2/75 px-5 py-2.5 shadow-[0_12px_40px_-12px_rgba(15,23,42,0.25)] backdrop-blur-xl"
            : "mt-0 max-w-7xl rounded-none border border-transparent bg-transparent px-2 py-5"
        }`}
      >
        <Logo />
        <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
          {LINKS.map(([href, label]) => {
            const active = href === path;
            return (
              <Link
                key={href}
                href={href}
                className={`rounded-lg px-3 py-2 font-sub text-sm transition-colors ${active ? "text-paper" : "text-muted hover:text-paper"}`}
              >
                {label}
              </Link>
            );
          })}
        </nav>
        <Link
          href="/login"
          className="rounded-xl bg-paper px-4 py-2 font-sub text-sm font-medium text-ink transition-transform hover:-translate-y-0.5 active:translate-y-0"
        >
          Open dashboard
        </Link>
      </div>
    </header>
  );
}
