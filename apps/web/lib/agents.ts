import { api, companyId, token } from "./api";

export type Agent = {
  id: string;
  name: string;
  kind: string; // reconciler | accruals | variance | auditor | custom
  summary: string;
  proposes: string[];
  tools: string[];
  builtin: boolean;
  status: string;
  owner?: string | null;
};

export type Catalog = { agents: Agent[]; tools: string[]; proposal_kinds: string[] };

export async function fetchCatalog(): Promise<Catalog> {
  const r = await fetch("/api/agents/catalog");
  if (!r.ok) throw new Error(`Could not load agents (HTTP ${r.status}). Is the API running?`);
  return r.json();
}

/** Built-in agents plus, when signed in, the agents registered in the current workspace. */
export async function fetchAllAgents(): Promise<{ agents: Agent[]; signedIn: boolean; catalog: Catalog }> {
  const catalog = await fetchCatalog();
  const cid = companyId();
  if (!token() || !cid) return { agents: catalog.agents, signedIn: false, catalog };
  try {
    const mine: Agent[] = await api(`/companies/${cid}/agents`);
    return { agents: [...catalog.agents, ...mine], signedIn: true, catalog };
  } catch {
    return { agents: catalog.agents, signedIn: false, catalog };
  }
}

export async function registerAgent(body: { name: string; summary: string; proposes: string[]; tools: string[] }): Promise<Agent> {
  const cid = companyId();
  if (!token() || !cid) throw new Error("Sign in first.");
  return api(`/companies/${cid}/agents`, { method: "POST", body: JSON.stringify(body) });
}
