import { api, type Company, companyId, setCompany, setToken, token } from "./api";

/** GET with the user's token that never redirects: the marketplace is public, so an expired session just means "signed out". */
async function quietGet<T>(path: string): Promise<T | null> {
  const t = token();
  if (!t) return null;
  const r = await fetch(`/api${path}`, { headers: { Authorization: `Bearer ${t}` } });
  if (r.status === 401) { setToken(null); return null; }
  if (!r.ok) throw new Error(`HTTP ${r.status} for ${path}`);
  return r.json();
}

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

/** The current workspace id. If signed in but none is chosen yet (e.g. straight after login), pick the first one from /me. */
async function ensureCompany(): Promise<string | null> {
  if (!token()) return null;
  const cur = companyId();
  if (cur) return cur;
  const me = await quietGet<{ companies: Company[] }>("/me");
  const first = me?.companies[0];
  if (!first) return null;
  setCompany(first.id);
  return first.id;
}

export type Catalog = { agents: Agent[]; tools: string[]; proposal_kinds: string[] };

export async function fetchCatalog(): Promise<Catalog> {
  const r = await fetch("/api/agents/catalog");
  if (!r.ok) throw new Error(`Could not load agents (HTTP ${r.status}). Is the API running?`);
  return r.json();
}

/** Built-in agents plus, when signed in, the agents registered in the current workspace. */
export async function fetchAllAgents(): Promise<{ agents: Agent[]; signedIn: boolean; catalog: Catalog }> {
  const catalog = await fetchCatalog();
  try {
    const cid = await ensureCompany();
    if (!cid) return { agents: catalog.agents, signedIn: false, catalog };
    const mine = await quietGet<Agent[]>(`/companies/${cid}/agents`);
    if (!mine) return { agents: catalog.agents, signedIn: false, catalog };
    return { agents: [...catalog.agents, ...mine], signedIn: true, catalog };
  } catch {
    return { agents: catalog.agents, signedIn: false, catalog };
  }
}

export async function registerAgent(body: { name: string; summary: string; proposes: string[]; tools: string[] }): Promise<Agent> {
  const cid = await ensureCompany();
  if (!cid) throw new Error("Sign in first.");
  return api(`/companies/${cid}/agents`, { method: "POST", body: JSON.stringify(body) });
}
