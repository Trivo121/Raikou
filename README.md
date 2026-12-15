# Raikou

**AI that reads satellite imagery — radar and optical — and only says what it measured.**

Satellite radar sees through cloud and darkness, which is why it matters for floods, shipping and disaster response. But a SAR image is not a photograph: it is a map of how surfaces bounced a microwave back, and a model trained on photographs reads it as noise. Optical imagery is easier to look at but just as easy to over-claim about.

Raikou turns a Sentinel-1 or Sentinel-2 scene into something you can ask questions about **without anything being invented**. Every answer traces back to a measurement, a patch, or a calibrated number — and where nothing supports an answer, it says so.

---

## What it does

**SAR (Sentinel-1)**

- **Two ways in** — upload a SAFE archive, or draw an area and let the server fetch it from Copernicus (an AOI subset is **~3 MB instead of 1.7 GB**, at native 10 m)
- **Scattering classification** — surface / double-bounce / volume / rough, fitted per scene and *rejected* when the scene cannot support a fit
- **Patch retrieval** — SARCLIP embeddings in Qdrant, scoped per project
- **Grounded chat** — cites the patch or measurement behind every claim; refuses to count objects no detector has seen

**Optical (Sentinel-2)**

- **Land-cover map** — 5 classes for India from a fine-tuned OlmoEarth model, with a calibrated score and *agreement* with WorldCover (never "accuracy")
- **Inspect a spot · Measure an area · Where to doubt the map · Looks similar** — all computed from the stored rasters
- **Chat written by code** — answers from the run's record, a curated reference corpus, and a "cite this map" card; a model phrases a reply only as a fallback, and that text is checked before it is shown
- **GIS bundle** — GeoTIFFs with QGIS styles, ready to open

**Under both**

- **Durable processing** — staged, resumable jobs that survive restarts and spot interruptions
- **Direct-to-storage uploads** — scene bytes never pass through the API

---

## Architecture at a glance

```mermaid
flowchart LR
    UI["Browser<br/>React + MapLibre<br/>(Vercel)"] <--> API["API<br/>FastAPI"]
    UI -.->|presigned| S3[("S3<br/>imagery")]
    API --> PG[("Postgres<br/>Supabase")]
    PG --> D["Outbox<br/>dispatcher"] --> R[("Redis<br/>Streams")]
    R --> W["Workers<br/>CPU · GPU · Optical"]
    W --> PG & S3
    W --> Q[("Qdrant<br/>vectors")]
    API --> Q
    API --> V["vLLM<br/>InternVL2.5"]

    style API fill:#0ea5e9,color:#fff,stroke:#0284c7
    style W fill:#8b5cf6,color:#fff,stroke:#7c3aed
    style D fill:#f59e0b,color:#fff,stroke:#d97706
```

Postgres is the only source of truth; Redis only wakes workers, so losing it delays work but never loses it. The full design — pipelines, job system, chat policy, storage, deployment and failure modes — is in **[docs/system-design.md](docs/system-design.md)**.

---

## Repository layout

| Path | What's there |
|---|---|
| [`backend/`](backend) | FastAPI app, workers, pipelines, domain services, tests |
| [`frontend/`](frontend) | React 18 + Vite SPA (deployed on Vercel) |
| [`supabase/migrations/`](supabase/migrations) | Database schema, applied in filename order |
| [`training/optical_phase0/`](training/optical_phase0) | Notebooks and code that train the optical land-cover model |
| [`deployment/`](deployment) | systemd units, nginx/Caddy, deploy script, optical and GCP runbooks |
| [`docs/`](docs) | System design, API, data model, configuration, development, deployment |
| [`report/`](report) | Internship project report and figures |
| [`docker-compose.yml`](docker-compose.yml) | Local stack: Redis, MinIO, Qdrant, API, dispatcher, workers (+ `gpu`, `release` profiles) |

---

## Quick start

```bash
cp .env.example backend/.env                # Supabase, storage, Qdrant, Copernicus
cp frontend/.env.example frontend/.env.local

docker compose up --build -d                # API, dispatcher, CPU worker + Redis/MinIO/Qdrant
# docker compose --profile gpu up --build -d  # + vLLM and the GPU worker

cd frontend && npm install && npm run dev   # http://localhost:5173
```

Apply [`supabase/migrations`](supabase/migrations) to your Supabase project first. Full instructions, tests and conventions: **[docs/development.md](docs/development.md)**.

---

## Stack

| Layer | Choice |
|---|---|
| Frontend | React 18 · Vite · MapLibre GL · TanStack Query · Tailwind |
| API | FastAPI · Pydantic v2 |
| Jobs | Postgres outbox · Redis Streams consumer groups · Postgres leases |
| Data | Supabase (Auth + Postgres) · S3 (MinIO locally) · Qdrant |
| Models | SARCLIP ViT-L/14 · BigEarthNet ResNet50 · InternVL2.5-2B via vLLM · OlmoEarth v1.2 + Raikou India LULC head |
| Imagery | Copernicus Data Space — OData catalogue, Sentinel Hub, Process API |
| Hosting | Vercel (frontend) · one AWS g4dn.2xlarge with a T4 (backend) |

---

## What it will not do

Stated plainly, because the alternative is a system that sounds confident and is wrong.

- **It will not count ships.** No validated detector has run. That is an absence of evidence, not evidence of absence.
- **It will not name a land use from radar.** Paddy, mangrove and plantation can share a scattering mechanism. It reports the mechanism, not the use.
- **It will not treat similarity as identity.** A nearest neighbour is a similar-looking patch, not proof of what is in it.
- **It will not call agreement accuracy.** The optical map is compared with WorldCover-derived labels, which have errors of their own.
- **It will not pretend a small scene is a large one.** Where a subset lacks the variety to fit thresholds, it reports which numbers it fell back to.

---

## Documentation

| | |
|---|---|
| [System design](docs/system-design.md) | How it works and why |
| [API reference](docs/api-reference.md) | Endpoints and the chat stream format |
| [Data model](docs/data-model.md) | Tables, enums, storage keys, vectors |
| [Configuration](docs/configuration.md) | Every environment variable |
| [Development](docs/development.md) | Local setup, tests, code map, conventions |
| [Deployment](docs/deployment.md) | Vercel, the GPU box, rollback |
| [Contributing](CONTRIBUTING.md) | How to make a change |
