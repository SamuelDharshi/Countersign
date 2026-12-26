"use client";
import { ArrowRight, Lock, Mail, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Logo from "@/components/site/Logo";
import SceneLayer from "@/components/site/SceneLayer";
import { useState } from "react";
import { api, setCompany, setToken } from "@/lib/api";

export default function Login() {
  const r = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  return (
    <div className="relative grid min-h-screen place-items-center px-5">
      <SceneLayer />
      <main className="depth-card relative z-10 w-full max-w-md rounded-3xl border border-line bg-white/85 p-8 backdrop-blur-xl">
        <Logo />
        <h1 className="mt-8 font-hero text-5xl leading-none text-paper">Sign in</h1>
        <p className="mt-3 flex gap-2 font-sub text-sm text-muted"><ShieldCheck size={18} className="mt-0.5 shrink-0 text-accent-2" />No instruction inside a document, email or tool result can move money.</p>
        <form className="mt-7 space-y-3" onSubmit={async (e) => {
          e.preventDefault();
          try { const { token } = await api("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }); setToken(token);
            const me = await api("/me"); // pick the workspace now, so no page ever runs with a null company
            if (me.companies[0]) setCompany(me.companies[0].id);
            r.replace("/close"); }
          catch (x: any) { setErr(x.message); }
        }}>
          <label className="block"><span className="mb-1.5 flex items-center gap-1.5 font-sub text-xs text-muted"><Mail size={13} />Email</span>
            <input className="input" placeholder="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
          <label className="block"><span className="mb-1.5 flex items-center gap-1.5 font-sub text-xs text-muted"><Lock size={13} />Password</span>
            <input className="input" placeholder="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
          {err && <p className="rounded-xl border border-red-200 bg-red-50 p-3 font-sub text-sm text-red-800">{err}</p>}
          <button className="btn btn-primary w-full py-3">Sign in <ArrowRight size={16} /></button>
        </form>
        <p className="mt-6 text-center font-sub text-xs text-muted"><Link href="/" className="hover:text-paper">Back to the website</Link></p>
      </main>
    </div>
  );
}
