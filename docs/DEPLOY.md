# How the live site is deployed

The live site runs on free tiers, with no card:
* **Website** (`apps/web`): Vercel project `countersign`, served at `countersign.luffyy.tech` (DNS: a CNAME to the target Vercel shows for the domain). `API_URL` points at the API project below.
* **API** (`index.py` + `vercel.json` at the repo root): Vercel project `countersign-api`, deployed with `vercel deploy --prod` from the repo root. `.vercelignore` keeps the large OK ledger out of the upload; the small attack corpus in `data/raw/injection` is included because the simulation reads it. Environment variables: `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_EXTRA_BODY` (turns off model thinking), `CLOSE_WAIT=1`, `CLOSE_WAIT_SECONDS`. `vercel.json` pins the function to `iad1`, next to the Neon database.
* **Database**: Neon (direct connection, not pooled). **Redis**: Upstash.
* Vercel stops background threads once a response is sent, so with `CLOSE_WAIT=1` a close-run request stays open until the run ends (about four minutes with the Auditor reviewing every proposal). The vendor-fraud simulation therefore does not start a close; the Close page has its own **Start close** button.

The Render and Docker instructions below are an alternative for hosts that run containers.

# Deploy on Render (frontend at countersign.luffyy.tech)

Free plan notes: free web services sleep after idle time (the first request is slow), and a free Postgres database expires after a limited time. Check Render's current limits before relying on them.

## 1. Create the services
1. Sign in at https://dashboard.render.com and connect your GitHub account.
2. **New > Blueprint**, pick the `SamuelDharshi/Countersign` repo, branch `main`. Render reads `render.yaml` and proposes: a Postgres database, a Key Value (Redis) store, `countersign-api` and `countersign-web`.
3. Press **Apply** (or **Manual sync** on an existing Blueprint). Nothing is prompted: the LLM values are added afterwards.
   * Render allows one free Postgres database per account. If the sync says "cannot have more than one active free tier database", delete your other free database first (or use a paid plan).
4. The first build takes several minutes. `countersign-api` runs `alembic upgrade head` at start.

### Add the LLM values (after the services are Live)
Open `countersign-api` > **Environment** and add:
* `LLM_MODEL` — an NVIDIA NIM chat model id (see https://integrate.api.nvidia.com/v1/models), for example `thinkingmachines/inkling-2-mini`
* `LLM_API_KEY` — a key from https://build.nvidia.com
Save; Render redeploys. Without them the agents fail closed (the gate escalates everything).

## 2. Seed the database and create a user (one time, from your computer)
Free services have no shell, so run these locally against Render's database.
1. In Render open `countersign-db` > **Connections** and copy the **External Database URL**.
2. In a terminal in this repo (venv active):
   ```bash
   export DATABASE_URL="<External Database URL>?sslmode=require"   # PowerShell: $env:DATABASE_URL="..."
   python scripts/fetch_data.py && python scripts/fetch_drift.py && python scripts/fetch_injection.py
   python -m alembic upgrade head
   python -m core.seed.run
   CREATE_USER_PASSWORD='choose-a-long-password' python -m apps.api.cli create-user --email you@example.com --name You --role controller
   ```
   The seed needs internet (live FX rates). Do not commit or share the URL.

## 3. Put the frontend on countersign.luffyy.tech
1. Render: `countersign-web` > **Settings > Custom Domains > Add Custom Domain** > enter `countersign.luffyy.tech`.
2. Render shows a CNAME target (like `countersign-web.onrender.com`).
3. At the DNS provider for `luffyy.tech`, add: type `CNAME`, name/host `countersign`, value = the target Render showed. If the provider adds the domain for you, enter only `countersign`.
4. Back in Render press **Verify**. DNS can take minutes to hours. Render then issues the HTTPS certificate on its own.

## 4. Check it
* `https://countersign.luffyy.tech` loads the landing page.
* `https://countersign.luffyy.tech/api/health` returns ok (the web service forwards `/api` to the API service).
* Sign in with the user from step 2, open **Close run**, press **Simulate vendor fraud**.
