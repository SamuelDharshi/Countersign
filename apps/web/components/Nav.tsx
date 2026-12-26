"use client";
import { BarChart3, BookOpenCheck, GitBranch, GraduationCap, Inbox, ListChecks, LogOut, ShieldAlert, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import Logo from "@/components/site/Logo";
import { api, Company, companyId, setCompany, setToken, token } from "@/lib/api";

const LINKS: [string, string, LucideIcon][] = [
  ["/close", "Close run", ListChecks], ["/queue", "Approval queue", Inbox], ["/journal", "Journal & audit", BookOpenCheck], ["/attacks", "Attacks", ShieldAlert],
  ["/learning", "Learning", GraduationCap], ["/metrics", "Metrics", BarChart3], ["/traces", "Traces", GitBranch],
];

export default function Nav() {
  const path = usePathname();
  const router = useRouter();
  const [companies, setCompanies] = useState<Company[]>([]);
  const [cid, setCid] = useState<string | null>(null);
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 24);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);

  useEffect(() => {
    if (path.startsWith("/login")) return;
    if (!token()) { router.replace("/login"); return; }
    api("/me").then((m) => {
      setCompanies(m.companies);
      const cur = companyId();
      const pick = m.companies.find((c: Company) => c.id === cur) ?? m.companies[0];
      if (pick) { setCompany(pick.id); setCid(pick.id); }
    }).catch(() => {});
  }, [path, router]);

  if (path.startsWith("/login")) return null;
  const co = companies.find((c) => c.id === cid);
  return (
    <header className="pointer-events-none fixed inset-x-0 top-0 z-50 px-4">
      <div className={`pointer-events-auto mx-auto transition-all duration-300 ${scrolled ? "mt-3 max-w-6xl rounded-2xl border border-line bg-white/80 px-4 py-2 shadow-[0_12px_40px_-12px_rgba(15,23,42,0.25)] backdrop-blur-xl" : "mt-3 max-w-7xl rounded-2xl border border-line bg-white/60 px-4 py-2 backdrop-blur-md"}`}>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
          <Logo />
          <nav aria-label="Dashboard" className="flex items-center gap-0.5">
            {LINKS.map(([href, label, Icon]) => {
              const on = path === href || path.startsWith(href);
              return (
                <Link key={href} href={href} className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-sub text-sm transition-colors ${on ? "bg-accent/10 text-accent" : "text-muted hover:bg-ink-3 hover:text-paper"}`}>
                  <Icon size={15} strokeWidth={1.8} /><span className="hidden xl:inline">{label}</span>
                </Link>
              );
            })}
          </nav>
          <div className="ml-auto flex items-center gap-2.5 font-sub text-sm">
            {co && <span className="rounded-lg border border-line bg-white px-2.5 py-1 text-paper"><span className="max-w-40 truncate align-bottom inline-block">{co.name}</span> <span className="text-muted">· {co.role}</span></span>}
            {companies.length > 1 && (
              <select className="rounded-lg border border-line bg-white px-1.5 py-1" value={cid ?? ""} onChange={(e) => { setCompany(e.target.value); location.reload(); }}>
                {companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            )}
            <button className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-muted hover:bg-ink-3 hover:text-paper" onClick={() => { setToken(null); router.replace("/login"); }}><LogOut size={15} />Sign out</button>
          </div>
        </div>
        {co?.synthetic && <p className="mt-1.5 border-t border-line pt-1.5 text-center font-sub text-xs text-amber-800">This company is SYNTHETIC: built on a public ledger; all vendors and documents are fictional. Payments are sandbox only.</p>}
      </div>
    </header>
  );
}
