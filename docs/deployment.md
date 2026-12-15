# Deployment

Production is split in two: the **frontend on Vercel** and the **backend on one GPU box**. Supabase (auth + Postgres) and S3 are managed services shared by both. The architecture behind this is in [system-design.md §13](system-design.md#13-deployment-topology).

| Piece | Where | Deployed by |
|---|---|---|
| React SPA | Vercel project for `frontend/` | A push to `main` on GitHub |
| API, dispatcher, workers, vLLM, Redis, Qdrant, nginx | AWS `g4dn.2xlarge` (1× T4), `api.raikou.site` | [`deployment/deploy-from-github.sh`](../deployment/deploy-from-github.sh) run on the box |
| Database schema | Supabase | Migrations in [`supabase/migrations`](../supabase/migrations) |
| Optical model release | Box disk, `~/backend/models/olmoearth_india_v1_2/` | By hand, checked by [`deployment/optical`](../deployment/optical/README.md) |
| SAR model weights | Box disk, `~/backend/models/` (~13 GB) | By hand; never in git |

---

## Frontend (Vercel)

[`frontend/vercel.json`](../frontend/vercel.json) builds with `npm ci && npm run build`, serves `dist/`, and **rewrites `/api/*`, `/healthz` and `/readyz` to `https://api.raikou.site`**, so the browser talks to the API on its own origin. All other paths fall back to `index.html` for client-side routing.

Set `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` and `VITE_API_URL` in the Vercel project settings.

> nginx on the box serves a small static page at `api.raikou.site` itself. That is **not** the app; the app is only the Vercel deployment.

## Backend (GPU box)

### Services

| systemd unit | Runs | Python env |
|---|---|---|
| [`sar-backend.service`](../deployment/sar-backend.service) | `uvicorn main:app` on `127.0.0.1:8000` (with the localhost override) | `~/sar_env` |
| [`raikou-outbox-dispatcher.service`](../deployment/raikou-outbox-dispatcher.service) | Postgres outbox → Redis Streams | `~/sar_env` |
| [`raikou-worker-cpu@N.service`](../deployment/raikou-worker-cpu@.service) | CPU stages | `~/sar_env` |
| [`raikou-worker-gpu@0.service`](../deployment/raikou-worker-gpu@.service) | SARCLIP embeddings | `~/sar_env` |
| [`raikou-worker-optical@0.service`](../deployment/raikou-worker-optical@.service) | OlmoEarth land cover | `~/olmoearth_env` (Python 3.12) |
| [`sarchat-vllm.t4.service`](../deployment/sarchat-vllm.t4.service) | vLLM in Docker on `127.0.0.1:8001`, fp16, one sequence | Docker |
| `redis-server`, `nginx`, Qdrant container | Supporting services | — |

Drop-in overrides:

- [`sar-backend-localhost.override.conf`](../deployment/sar-backend-localhost.override.conf) — bind uvicorn to localhost so only nginx reaches it.
- [`sar-backend-sarclip-cpu.override.conf`](../deployment/sar-backend-sarclip-cpu.override.conf) — the API embeds search queries on CPU, leaving the T4 to vLLM and the workers.

nginx config: [`raikou-api.nginx.conf`](../deployment/raikou-api.nginx.conf) (4 MiB body cap, security headers, `/api/` proxy with buffering off for NDJSON streaming). TLS is issued with certbot.

### Routine deploy

Order matters:

1. **Apply new migrations** to Supabase first (backward-compatible by design).
2. **Push** the code to `main` on GitHub.
3. **On the box**, as `ubuntu`:

   ```bash
   curl -fsSL https://raw.githubusercontent.com/Trivo121/Raikou/main/deployment/deploy-from-github.sh | bash
   ```

The script:

1. Clones `main` into `~/raikou-src`.
2. **Pre-flight**: validates the new code's production config against the box's real `~/backend/.env` — nothing is stopped if this fails.
3. Stops the API.
4. Backs up the current code to `~/backend-backup-<timestamp>`.
5. `rsync --delete` into `~/backend`, excluding `/.env`, `/sessions` and `/models` (add to that list, never remove from it).
6. Installs Python dependencies.
7. Applies idempotent migrations it knows about.
8. Restarts services and prints `/healthz`, `/readyz` and vLLM status, then a one-line rollback.

### Rollback

The script prints the exact command; it has this shape:

```bash
sudo systemctl stop sar-backend && rm -rf ~/backend && mv ~/backend-backup-<timestamp> ~/backend && sudo systemctl start sar-backend
```

Restart the workers and dispatcher afterwards. Old backups take disk space; check `df -h` and remove ones you no longer need.

### After a deploy

```bash
curl -s localhost:8000/readyz | python3 -m json.tool
systemctl status sar-backend raikou-outbox-dispatcher raikou-worker-cpu@1 raikou-worker-gpu@0 raikou-worker-optical@0 sarchat-vllm --no-pager
journalctl -u raikou-worker-cpu@1 -n 100 --no-pager
```

If either requirements file changed, re-run the optical setup script without `--cdse` (it spends no processing units) — see [`deployment/optical/README.md`](../deployment/optical/README.md).

## Local "production-like" stack

[`docker-compose.yml`](../docker-compose.yml) with `--profile release` adds a Caddy gateway ([`deployment/Caddyfile`](../deployment/Caddyfile)) that serves `frontend/dist` and proxies the API with automatic TLS for `PUBLIC_HOST`. Useful for a single-host demo; not how production runs today.

## Other runbooks

| Runbook | When |
|---|---|
| [`deployment/optical/README.md`](../deployment/optical/README.md) | Setting up or updating the optical venv and model release; smoke test |
| [`deployment/gcp/README.md`](../deployment/gcp/README.md) | Draft plan for moving the box to a GCP `g2-standard-8` (L4). Not executed |
| [`training/optical_phase0/README.md`](../training/optical_phase0/README.md) | Rebuilding or retraining the optical model |
| [`deployment/legacy/`](../deployment/legacy/README.md) | Retired scripts, kept for reference only |

## Operational notes

- The box's SSH key and `.env` are never committed; request access from the project owner.
- Supabase is reached through its connection pooler; use the pooler connection string for `SUPABASE_DB_URL` if direct connections fail on the box's network.
- The box may be stopped to save cost. After a start, check `readyz`; the public DNS must point at the box's current address.
