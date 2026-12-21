"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, Company, companyId, setCompany, setToken, token } from "@/lib/api";

const LINKS = [
  ["/", "Close run"], ["/queue", "Approval queue"], ["/journal", "Journal & audit"], ["/attacks", "Attacks"],
  ["/learning", "Learning"], ["/metrics", "Metrics"], ["/traces", "Traces"],
];

export default function Nav() {
  const path = usePathname();
  const router = useRouter();
  const [companies, setCompanies] = useState<Company[]>([]);
  const [cid, setCid] = useState<string | null>(null);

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
    <header className="border-b border-zinc-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
        <span className="font-semibold tracking-tight">Countersign</span>
        <nav className="flex flex-wrap gap-4 text-sm">
          {LINKS.map(([href, label]) => (
            <Link key={href} href={href} className={path === href || (href !== "/" && path.startsWith(href)) ? "font-medium text-black" : "text-zinc-500 hover:text-black"}>{label}</Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-3 text-sm">
          {co && <span className="rounded bg-zinc-100 px-2 py-1">{co.name} · {co.role}</span>}
          {companies.length > 1 && (
            <select className="rounded border px-1 py-0.5" value={cid ?? ""} onChange={(e) => { setCompany(e.target.value); location.reload(); }}>
              {companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          )}
          <button className="text-zinc-500 hover:text-black" onClick={() => { setToken(null); router.replace("/login"); }}>Sign out</button>
        </div>
      </div>
      {co?.synthetic && <div className="bg-amber-50 px-4 py-1 text-center text-xs text-amber-800">This company is SYNTHETIC: built on a public ledger; all vendors and documents are fictional. Payments are sandbox only.</div>}
    </header>
  );
}
