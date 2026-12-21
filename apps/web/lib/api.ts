"use client";

export type Company = { id: string; name: string; role: string; synthetic: boolean };

export function token(): string | null {
  return typeof window === "undefined" ? null : localStorage.getItem("cs_token");
}
export function setToken(t: string | null) {
  if (t) localStorage.setItem("cs_token", t);
  else localStorage.removeItem("cs_token");
}
export function companyId(): string | null {
  return typeof window === "undefined" ? null : localStorage.getItem("cs_company");
}
export function setCompany(id: string) {
  localStorage.setItem("cs_company", id);
}

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const t = token();
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(t ? { Authorization: `Bearer ${t}` } : {}), ...(init.headers ?? {}) },
  });
  if (res.status === 401 && typeof window !== "undefined" && !location.pathname.startsWith("/login")) {
    setToken(null);
    location.href = "/login";
  }
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch {}
    throw new Error(`${res.status}: ${typeof detail === "string" ? detail : JSON.stringify(detail)}`);
  }
  const ct = res.headers.get("content-type") ?? "";
  return (ct.includes("json") ? res.json() : res.text()) as Promise<T>;
}
