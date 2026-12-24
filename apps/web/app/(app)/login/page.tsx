"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, setCompany, setToken } from "@/lib/api";

export default function Login() {
  const r = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  return (
    <main className="mx-auto mt-24 w-full max-w-sm space-y-4 rounded-lg border bg-white p-6 shadow-sm">
      <h1 className="text-lg font-semibold">Countersign</h1>
      <p className="text-sm text-zinc-500">No instruction inside a document, email or tool result can move money.</p>
      <form className="space-y-3" onSubmit={async (e) => {
        e.preventDefault();
        try { const { token } = await api("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }); setToken(token);
          const me = await api("/me"); // pick the workspace now, so no page ever runs with a null company
          if (me.companies[0]) setCompany(me.companies[0].id);
          r.replace("/close"); }
        catch (x: any) { setErr(x.message); }
      }}>
        <input className="w-full rounded border px-3 py-2" placeholder="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        <input className="w-full rounded border px-3 py-2" placeholder="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        {err && <p className="text-sm text-red-700">{err}</p>}
        <button className="w-full rounded bg-black px-3 py-2 text-white">Sign in</button>
      </form>
    </main>
  );
}
