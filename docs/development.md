# Development Guide

How to run Raikou locally, run the tests, and make changes that fit the codebase.

---

## Prerequisites

| Tool | Version | For |
|---|---|---|
| Docker + Docker Compose | recent | Redis, MinIO, Qdrant, API, dispatcher, workers |
| Node.js | 18+ | Frontend (Vite) |
| Python | 3.11 (SAR stack), 3.12 (optical worker) | Running backend code or tests outside Docker |
| GDAL / rasterio | system packages | Raster stages and their tests |
| A Supabase project | — | Auth and Postgres (there is no local Postgres in compose) |
| NVIDIA GPU + container toolkit | optional | `gpu` profile: vLLM and the SARCLIP worker |
| Copernicus Data Space OAuth client | optional | Fetching scenes instead of uploading |

## 1. Configure

```bash
cp .env.example backend/.env           # compose reads backend/.env
cp frontend/.env.example frontend/.env.local
```

Fill in at least `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` and `SUPABASE_DB_URL` in `backend/.env`, and `VITE_SUPABASE_URL` / `VITE_SUPABASE_ANON_KEY` in `frontend/.env.local`. Every variable is described in [configuration.md](configuration.md).

## 2. Apply the database schema

Apply [`supabase/migrations`](../supabase/migrations) to your Supabase project in filename order — with the Supabase CLI (`supabase db push`) or by running each file in the SQL editor. `/readyz` reports a missing schema.

## 3. Run the backend

```bash
docker compose up --build -d                     # redis, minio, qdrant, api, dispatcher, worker-cpu
docker compose --profile gpu up --build -d       # + vllm and worker-gpu (needs an NVIDIA GPU and model weights in ./models)
docker compose logs -f api worker-cpu
```

- API: <http://localhost:8000> · OpenAPI docs: <http://localhost:8000/docs> · readiness: <http://localhost:8000/readyz>
- MinIO console: <http://localhost:9001>

Without the `gpu` profile, scenes stop at `embed_patches` (nothing consumes the GPU stream) — enough to work on uploads, acquisitions and the job system. The optical worker is not in compose; it needs the OlmoEarth release and its own venv ([`deployment/optical`](../deployment/optical/README.md)).

## 4. Run the frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
npm run build && npm run preview   # production build
```

Map and bundler bugs (MapLibre workers in particular) can appear only in the production build. Check UI changes to the map with `npm run build && npm run preview`, not only `npm run dev`.

## 5. Tests

Backend tests are pytest, in [`backend/tests`](../backend/tests). [`requirements-test.txt`](../backend/requirements-test.txt) holds everything they need; torch is not required.

```bash
cd backend
python -m pip install -r requirements-test.txt
python -m pytest                       # everything
python -m pytest tests/test_optical_chat.py -q   # one file
```

- Pure-logic tests (chat policy, citations, corpus, scattering maths, records) need only numpy/pydantic.
- Raster tests need rasterio/GDAL; route tests use FastAPI's test client with I/O stubbed.
- Fixtures live in `tests/fixtures` and `tests/data`; keep them small.

There is no frontend test suite yet; `npm run build` is the minimum check.

[CI](../.github/workflows/ci.yml) runs the tests on Python 3.11 and 3.12 and builds the frontend on every push to `main` and every pull request. On Windows without long-path support, some tests in `test_optical_stages_flow.py` fail because their temporary paths exceed 260 characters.

## Repository map

```
backend/
  main.py                 FastAPI app, middleware, health/readiness/metrics
  app/api/routes/         One module per resource (see docs/api-reference.md)
  app/api/deps.py         Auth + ownership dependencies
  app/core/               Settings, middleware, logging/metrics
  app/schemas/            Pydantic request/response models
  app/services/
    acquisitions/         Copernicus SAR + Sentinel-2 search/fetch, AOI subsets
    ingestion/            SAFE reading, calibration + noise LUTs
    processing/           Scattering, scene record, chat policy, optical chat/learn/cite
    optical/              Optical grid, model, record, probe, zonal, trust, bundle, corpus
    models/               SARCLIP encoder, BigEarthNet land cover
    storage/              S3/MinIO adapter, Qdrant, payload schemas
    cache/                Redis clients and tenant-scoped caches
    jobs/                 Stream naming and job publishing
  app/workers/            Dispatcher, runner, SAR + optical stage graphs, repository
  scripts/                Credential checks, VRAM profiling, corpus verification
  tests/                  pytest suite
frontend/src/
  pages/                  Landing, Login, Dashboard, ProjectWorkspace, OpticalPage
  components/             Map picker, upload, Copernicus search, job card, chat, cite
  services/               API client, multipart uploader
supabase/migrations/      Schema, applied in filename order
training/optical_phase0/  Colab notebooks + package that train the optical model
deployment/               systemd units, nginx/Caddy, deploy script, optical + GCP runbooks
report/                   Internship report (docx/pdf) and figures
docs/                     This documentation
```

## Conventions

**Code**

- Routes stay thin: auth, ownership, validation, then a service call. Logic that decides what may be said (policies, records, citations) is pure and unit-tested.
- New pipeline work is a stage in a stage graph, not a background thread or a long request. Stages must be idempotent and read their inputs from object storage.
- Name things by what they are, and keep the milestone prefix (`M3_…`, `m9_…`) on settings and migrations that belong to a milestone.
- Wording rules apply to code that writes user-facing text: *agreement* (not accuracy) for optical; *mechanism* (not land use) for SAR; no object counts without a detector. See [system-design §2](system-design.md#2-design-principles).

**Secrets**

- Never commit `.env`, `*.pem`, `*.key` or AWS credential CSVs — `.gitignore` blocks the usual names; check `git status` before committing anyway.
- Frontend env files may contain only public values.

**Commits**

- Conventional-style subjects: `feat(optical): …`, `fix(workers): …`, `docs: …`, `chore: …`.
- Schema changes ship as a new migration file, never as an edit to an applied one.
- Update the relevant page in `docs/` in the same commit when behaviour, endpoints, settings or tables change.

## Useful scripts

| Script | Does |
|---|---|
| [`backend/scripts/check_storage_credentials.py`](../backend/scripts/check_storage_credentials.py) | Verifies bucket access with the configured credentials |
| [`backend/scripts/check_copernicus_credentials.py`](../backend/scripts/check_copernicus_credentials.py) | Verifies the CDSE OAuth client |
| [`backend/scripts/profile_sarclip_vram.py`](../backend/scripts/profile_sarclip_vram.py) | Measures SARCLIP VRAM on the target GPU |
| [`backend/scripts/measure_vllm_tokens.py`](../backend/scripts/measure_vllm_tokens.py) | Measures prompt token use against vLLM |
| [`backend/scripts/verify_corpus.py`](../backend/scripts/verify_corpus.py) | Re-checks the optical reference corpus against its live sources |
