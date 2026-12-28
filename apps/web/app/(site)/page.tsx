import Landing from "@/components/site/Landing";
import type { Agent } from "@/lib/agents";

export const dynamic = "force-dynamic";

async function builtinAgents(): Promise<Agent[]> {
  const rawBase = process.env.API_URL ?? "http://localhost:8000";
  const base = /^https?:\/\//.test(rawBase) ? rawBase : `http://${rawBase}`; // same default as the /api rewrite in next.config.ts
  const r = await fetch(`${base}/api/agents/catalog`, { cache: "no-store" });
  if (!r.ok) throw new Error(`API returned HTTP ${r.status} for /api/agents/catalog`);
  return (await r.json()).agents;
}

export default async function Home() {
  // A sleeping or restarting API must not take the public landing page down: show the page and say the list is unavailable.
  try {
    return <Landing agents={await builtinAgents()} />;
  } catch {
    return <Landing agents={[]} agentsUnavailable />;
  }
}
