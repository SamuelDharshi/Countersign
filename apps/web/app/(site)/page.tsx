import Landing from "@/components/site/Landing";
import type { Agent } from "@/lib/agents";

export const dynamic = "force-dynamic";

async function builtinAgents(): Promise<Agent[]> {
  const base = process.env.API_URL;
  if (!base) throw new Error("API_URL is not set. Set it to the Countersign API (see .env.example).");
  const r = await fetch(`${base}/api/agents/catalog`, { cache: "no-store" });
  if (!r.ok) throw new Error(`API returned HTTP ${r.status} for /api/agents/catalog`);
  return (await r.json()).agents;
}

export default async function Home() {
  return <Landing agents={await builtinAgents()} />;
}
