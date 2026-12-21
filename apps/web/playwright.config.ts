import { defineConfig } from "@playwright/test";

// Fail fast: the e2e flow runs against a REAL deployment (API + Postgres + Redis + web). No fake backend exists.
for (const v of ["E2E_BASE_URL", "E2E_EMAIL", "E2E_PASSWORD"]) {
  if (!process.env[v]) throw new Error(`Missing required environment variable ${v}. Point it at a running Countersign stack and a seeded user (see docs/SETUP.md).`);
}
export default defineConfig({ testDir: "./e2e", timeout: 60_000, use: { baseURL: process.env.E2E_BASE_URL, trace: "retain-on-failure" } });
