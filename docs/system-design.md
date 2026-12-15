# Raikou — System Design

> **Scope.** How Raikou is built, why it is built that way, and how the pieces fail. This is the reference for anyone changing the backend, the pipelines or the deployment. For setup steps see [development.md](development.md); for endpoints see [api-reference.md](api-reference.md); for tables see [data-model.md](data-model.md).

---

## Contents

1. [What the system does](#1-what-the-system-does)
2. [Design principles](#2-design-principles)
3. [System context](#3-system-context)
4. [Components](#4-components)
5. [Control plane: auth, API, limits](#5-control-plane-auth-api-limits)
6. [Getting imagery in](#6-getting-imagery-in)
7. [The durable job system](#7-the-durable-job-system)
8. [SAR pipeline](#8-sar-pipeline)
9. [Optical pipeline](#9-optical-pipeline)
10. [Evidence, retrieval and chat](#10-evidence-retrieval-and-chat)
11. [Where data lives](#11-where-data-lives)
12. [Models and GPU budget](#12-models-and-gpu-budget)
13. [Deployment topology](#13-deployment-topology)
14. [Reliability and failure modes](#14-reliability-and-failure-modes)
15. [Security](#15-security)
16. [Observability](#16-observability)
17. [Limits and quotas](#17-limits-and-quotas)
18. [Key engineering decisions](#18-key-engineering-decisions)
19. [What it will not do](#19-what-it-will-not-do)
20. [Glossary and milestone names](#20-glossary-and-milestone-names)

---

## 1. What the system does

Raikou turns a satellite scene into something a person can ask questions about, and answers **only from what was measured**.

| Sensor | Input | What Raikou produces | How it answers |
|---|---|---|---|
| **SAR** (Sentinel-1 GRD) | Uploaded SAFE archive, or an area drawn on the map and fetched from Copernicus | Calibrated rasters, a scattering-mechanism map, patch embeddings (SARCLIP), a scene record | Grounded chat that cites the patch or measurement behind each claim; vLLM-hosted InternVL2.5 narrates from that evidence |
| **Optical** (Sentinel-2 L2A) | An area and a date drawn on the map, fetched through the Sentinel Hub Process API | A 5-class land-cover map (OlmoEarth India model), calibrated score and trust layers, spectral indices, a downloadable GIS bundle, window embeddings | Code-written answers: inspect a spot, measure an area, compare similar places, explain the references, cite the map. A model phrases a reply only as a checked fallback |

The goal is *understanding* a scene — what is there, how sure we are, and where to doubt the map — not running a detector.

---

## 2. Design principles

These are the rules the rest of the design follows. When a change conflicts with one of them, the change is wrong or the rule needs an explicit decision.

1. **Evidence-bound answers.** Every sentence a user reads is assembled from a stored measurement, a patch or a calibrated number, and names its source. Where nothing supports an answer, the system says so.
2. **Postgres is the only source of truth.** Redis, Qdrant and the object store hold either derived data or bytes referenced from Postgres. Losing Redis delays work; it never loses it.
3. **Scene bytes never pass through the API.** Browsers upload straight to object storage with presigned URLs; the API enforces a 4 MiB request cap.
4. **Every stage is resumable on its own.** A stage re-materialises its inputs from object storage, so worker disks are disposable and spot interruptions are survivable.
5. **Radiometry and units are explicit.** What form a raster holds (raw amplitude, calibrated sigma0, harmonised DN) is recorded on the artifact and branched on, never inferred.
6. **Honest wording.** Optical results are reported as *agreement with WorldCover-derived labels*, never "accuracy". SAR results report scattering *mechanism*, never land *use*. Similarity is never presented as identity.
7. **Fail visibly.** A scene that is missing an expected artifact does not reach `ready`. Fallbacks (e.g. fixed scattering thresholds) are reported to the user.

---

## 3. System context

```mermaid
flowchart LR
    User(["User<br/>browser"])
    subgraph Raikou
        FE["Frontend<br/>React SPA on Vercel"]
        BE["Backend<br/>API + workers on a GPU box"]
    end
    SB[("Supabase<br/>Auth + Postgres")]
    S3[("Object storage<br/>S3 / MinIO")]
    CDSE["Copernicus Data Space<br/>OData catalogue · Sentinel Hub"]

    User --> FE
    FE -->|"JWT, JSON, NDJSON"| BE
    FE -->|"sign-in"| SB
    FE -.->|"presigned PUT / GET"| S3
    BE --> SB
    BE --> S3
    BE -->|"search, subset, download"| CDSE
```

| External system | Used for | Notes |
|---|---|---|
| Supabase | User auth (JWT), Postgres (all durable state, RPCs, RLS) | The browser holds only the anon key; the backend uses the service key and a direct DB URL for workers |
| S3 (MinIO in development) | Source archives, rasters, previews, GIS bundles | Same S3-compatible adapter in both environments |
| Copernicus Data Space Ecosystem | Sentinel-1 catalogue + full download, Sentinel-1 AOI subsets, Sentinel-2 Process API | OAuth client-credentials only; switched off when credentials are blank |

---

## 4. Components

```mermaid
flowchart TB
    UI["<b>Browser</b><br/>React 18 · Vite · MapLibre · TanStack Query"]
    API["<b>API</b> — FastAPI<br/>auth · projects · uploads · acquisitions<br/>workspace · evidence chat · optical"]
    PG[("<b>Postgres</b> (Supabase)<br/>projects · scenes · jobs · tasks<br/>outbox · evidence · conversations")]
    DISP["<b>Outbox dispatcher</b><br/>Postgres → Redis Streams"]
    RS[("<b>Redis</b><br/>streams · rate limits · derived caches")]
    WC["<b>CPU workers</b><br/>GDAL / rasterio stages"]
    WG["<b>GPU worker</b><br/>SARCLIP embeddings"]
    WO["<b>Optical worker</b><br/>OlmoEarth LULC (own venv)"]
    VLLM["<b>vLLM</b><br/>InternVL2.5-2B (SARChat)"]
    S3[("<b>Object store</b><br/>S3 / MinIO")]
    QD[("<b>Qdrant</b><br/>sar_patches · optical_patches")]

    UI <--> API
    UI -.->|presigned| S3
    API --> PG
    API --> RS
    API --> QD
    API --> VLLM
    API --> S3
    PG --> DISP --> RS
    RS --> WC & WG & WO
    WC & WG & WO --> PG
    WC & WG & WO --> S3
    WC --> QD
    WC --> VLLM

    style API fill:#0ea5e9,color:#fff,stroke:#0284c7
    style DISP fill:#f59e0b,color:#fff,stroke:#d97706
    style WG fill:#8b5cf6,color:#fff,stroke:#7c3aed
    style WO fill:#8b5cf6,color:#fff,stroke:#7c3aed
```

| Component | Code | Process | Responsibility |
|---|---|---|---|
| Frontend | [`frontend/src`](../frontend/src) | Static SPA (Vercel) | Projects dashboard, SAR workspace, `/optical` map, chat panels, multipart uploader |
| API | [`backend/main.py`](../backend/main.py), [`backend/app/api/routes`](../backend/app/api/routes) | `uvicorn main:app` | Auth, ownership checks, validation, writes jobs to the outbox, streams chat, issues short-lived preview grants |
| Outbox dispatcher | [`backend/app/workers/dispatcher.py`](../backend/app/workers/dispatcher.py) | `python -m app.workers.dispatcher` | Claims pending dispatch rows in Postgres and publishes them to the right Redis Stream |
| Workers | [`backend/app/workers/runner.py`](../backend/app/workers/runner.py) | `python -m app.workers.runner --class {cpu,gpu,optical}` | Consume a stream, lease the task in Postgres, run one stage, enqueue the next |
| Stage handlers | [`stages.py`](../backend/app/workers/stages.py), [`optical_stages.py`](../backend/app/workers/optical_stages.py) | inside workers | The SAR and optical stage graphs |
| Domain services | [`backend/app/services`](../backend/app/services) | library | Acquisitions, ingestion/calibration, scattering, scene records, optical record/probe/zonal/trust, storage adapters |
| vLLM | [`deployment/sarchat-vllm*.service`](../deployment) | Docker container | OpenAI-compatible endpoint serving InternVL2.5-2B for SAR narration and the optical fallback |
| Training | [`training/optical_phase0`](../training/optical_phase0) | Colab notebooks | Builds, trains, calibrates and exports the optical land-cover release |
| Schema | [`supabase/migrations`](../supabase/migrations) | applied in filename order | Tables, enums, RPCs, RLS policies |

---

## 5. Control plane: auth, API, limits

**Authentication.** The browser signs in with Supabase Auth and sends the access token as `Authorization: Bearer …`. The API validates it with `supabase.auth.get_user()` ([`app/api/deps.py`](../backend/app/api/deps.py)) and every route then checks that the project, scene, job or artifact belongs to that user. There is no anonymous data access.

**Request pipeline.**

```mermaid
flowchart LR
    R["Request"] --> H["ReleaseHardeningMiddleware<br/>4 MiB body cap · Redis rate limit"]
    H --> C["CORS<br/>exact production origins"]
    C --> A["Route<br/>auth + ownership"]
    A --> S["Service layer"]
    S --> RH["ResponseHeadersMiddleware<br/>X-Request-ID · security headers"]
```

- Body cap: `MAX_API_REQUEST_BYTES` (4 MiB). Large bytes go to S3, never through the API.
- Rate limits: `API_RATE_LIMIT_PER_MINUTE` overall, tighter limits for upload initiation and acquisitions; counters live in Redis under `REDIS_KEY_PREFIX`.
- Production config is validated at startup (`settings.validate_startup()`); the deploy script runs the same validator against the box's real `.env` **before** stopping the running service.
- Legacy session-era routes (`ingestion`, `processing`, `search`) are mounted only when `ENABLE_LEGACY_SESSION_API=true` and are never part of the production surface.

---

## 6. Getting imagery in

### 6.1 SAR upload (presigned multipart)

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as API
    participant P as Postgres
    participant S as S3
    B->>A: POST /uploads/initiate (file manifest, client_request_id)
    A->>P: create_upload_plan_atomically()
    A->>S: CreateMultipartUpload
    A-->>B: upload plan
    loop each part
        B->>A: POST /uploads/{id}/parts/sign
        A-->>B: short-lived presigned URL
        B->>S: PUT part (bytes never touch the API)
    end
    B->>A: POST /uploads/{id}/complete
    A->>S: CompleteMultipartUpload + head-check
    A->>P: finalize_upload_plan() → scene + job + outbox row
    A-->>B: 202, job id
```

- `client_request_id` makes initiation idempotent; a refreshed tab can recover its plan via `GET /uploads/initiation/{client_request_id}`.
- Archive safety limits (size, entry count, compression ratio, central-directory size) are checked before any extraction ([`services/uploads/validation.py`](../backend/app/services/uploads/validation.py)).

### 6.2 SAR acquisition from Copernicus

`POST /acquisitions/search` queries the CDSE OData catalogue for Sentinel-1 GRD with product type and polarisation **locked server-side**. `POST /acquisitions` creates a scene through `start_scene_acquisition()`; its first stage, `fetch_source`, either:

- **subset mode** — renders only the drawn box through Sentinel Hub at a pinned 10 m (already calibrated, ~MBs), or
- **full mode** — downloads the whole SAFE product with resumable range requests.

Either way, `fetch_source` leaves exactly the `source_archive` artifact that an upload would, so every later stage is shared.

### 6.3 Optical acquisition (Sentinel-2)

`POST /optical/search` lists Sentinel-2 L2A passes for the drawn box; `POST /optical/runs` starts a run through `start_optical_acquisition()`, which also charges the run's estimated **processing units** against a per-user monthly budget and a global cap (`optical_processing_units_this_month()`). The optical `fetch_source` stage renders 12 bands + SCL for the chosen date through the Process API onto a native-UTM 10 m grid ([`services/optical/grid.py`](../backend/app/services/optical/grid.py)).

---

## 7. The durable job system

The pipeline is a **transactional outbox** feeding **Redis Streams consumer groups**, with **leases in Postgres** as the authority on who owns a task.

```mermaid
sequenceDiagram
    autonumber
    participant A as API
    participant P as Postgres
    participant D as Dispatcher
    participant R as Redis Stream<br/>(per class)
    participant W as Worker
    participant S as S3 / Qdrant

    A->>P: insert job + first task + dispatch row (one transaction)
    loop poll
        D->>P: claim_task_dispatches() (leased)
        D->>R: XADD {task_id, job_id}
        D->>P: settle dispatch
    end
    W->>R: XREADGROUP (blocks)
    W->>P: lease task (attempt n)
    W->>S: download inputs → run stage → upload outputs
    W->>P: record artifacts, complete task, enqueue next stage + dispatch
    W->>R: XACK
    Note over W,R: crashed worker → entry idles → XAUTOCLAIM by another worker<br/>expired Postgres lease → task re-claimable
```

| Property | How it is achieved |
|---|---|
| No lost work | The job, task and dispatch rows are written in one Postgres transaction. Redis is only a wake-up signal; the dispatcher republishes anything not settled |
| At-least-once, idempotent stages | Each stage re-reads inputs from S3 and overwrites its own outputs; patch and vector upserts are keyed |
| Crash recovery | Postgres task leases (`M3_TASK_LEASE_SECONDS`) plus `XAUTOCLAIM` of idle stream entries (`M3_STREAM_CLAIM_IDLE_MILLISECONDS`) |
| Bounded retries | `M3_TASK_MAX_ATTEMPTS` (default 5) with backoff; exhausted jobs fail with a user-facing error code via `fail_exhausted_job_dispatch()` |
| Routing by hardware | Three execution classes, each its own stream and consumer group: `cpu`, `gpu` (SARCLIP), `optical` (OlmoEarth, separate venv) |
| GPU contention | `M3_GPU_INFERENCE_CONCURRENCY` semaphore; the optical stage releases its CUDA cache after each run so vLLM and SARCLIP can share the T4 |
| Visibility | Every transition appends to `processing_job_events`, which the UI polls (`GET /jobs/{id}/events`) |
| Cancellation | `POST /jobs/{id}/cancel` sets a flag; the next worker to pick up the job runs `cleanup_cancelled_job`, which removes only derived outputs |

The stage graph is data, not code paths: `_NEXT_STAGE` in [`stages.py`](../backend/app/workers/stages.py) for SAR and `NEXT_STAGE` in [`optical_stages.py`](../backend/app/workers/optical_stages.py) for optical. A scene's `metadata.pipeline` selects which graph runs, so both share stage names, enums and the frontend job card.

---

## 8. SAR pipeline

| # | Stage | Class | Does | Progress |
|---|---|---|---|---|
| 0 | `fetch_source` | cpu | Copernicus scenes only: subset render or resumable full download → `source_archive` | 3 % |
| 1 | `validate_upload` | cpu | Head-checks every source object; verifies archive layout, product type and polarisation | 5 % |
| 2 | `extract_metadata` | cpu | Footprint, acquisition time, orbit, polarisations; records radiometric form | 15 % |
| 3 | `build_vrt` | cpu | GDAL VRT over the measurement rasters; applies calibration + noise LUTs for raw SAFE ([`ingestion/calibration.py`](../backend/app/services/ingestion/calibration.py)) | 25 % |
| 4 | `build_overview` | cpu | Whole-scene overview JPEG (≤ 1792 px edge, sized to InternVL's tiling budget) | 35 % |
| 5 | `tile_patches` | cpu | Tiles the scene into patches with georeferenced bounds | 50 % |
| 6 | `embed_patches` | **gpu** | SARCLIP ViT-L/14 embeddings per patch | 70 % |
| 7 | `index_vectors` | cpu | Upserts vectors to Qdrant `sar_patches`, scoped by user/project/scene | 85 % |
| 8 | `build_evidence` | cpu | Scattering-mechanism fit and map, BigEarthNet land-cover context, scene geography, the **scene record** | 95 % |
| 9 | `finalize` | cpu | Verifies every required artifact exists; only then marks the scene `ready` | 100 % |

**Scattering classification** ([`processing/scattering.py`](../backend/app/services/processing/scattering.py)) labels pixels as surface / double-bounce / volume / rough from VV/VH backscatter. Thresholds are fitted per scene (Otsu) and **rejected** when physically inconsistent (water threshold brighter than built-up), falling back to fixed C-band levels — and the record says which was used.

---

## 9. Optical pipeline

| # | Stage | Class | Does | Progress |
|---|---|---|---|---|
| 0 | `fetch_source` | cpu | Process API: one 12-band + SCL GeoTIFF per date, harmonised DN | 15 % |
| 1 | `validate_upload` | cpu | Shared head-check of every source object | 18 % |
| 2 | `extract_metadata` | cpu | Dates, clear-sky fractions, grid → scene metadata | 22 % |
| 3 | `build_overview` | cpu | True-colour JPEG of the clearest date | 30 % |
| 4 | `embed_patches` | **optical** | OlmoEarth India LULC model: class map, calibrated per-class probabilities, score, the full GIS bundle, encoder embeddings | 80 % |
| 5 | `build_evidence` | cpu | The optical scene record ([`optical/record.py`](../backend/app/services/optical/record.py)): class areas, indices, agreement with WorldCover, caveats | 90 % |
| 6 | `index_vectors` | cpu | 640 m window vectors → Qdrant `optical_patches` | 96 % |
| 7 | `finalize` | cpu | Every required artifact and vector present | 100 % |

**Classes:** Built-up · Agriculture · Forest & natural vegetation · Barren / wasteland · Water bodies & wetlands. Colours follow the ESA WorldCover palette.

**Model release.** Trained in [`training/optical_phase0`](../training/optical_phase0) on OlmoEarth v1.2 Base; temperature-scaled on validation tiles so a score of 80 means "about 80 % of such pixels agreed with WorldCover on held-out tiles". The release (weights, model card, `SHA256SUMS.txt`) lives on the box outside the repo and is checked on setup ([`deployment/optical`](../deployment/optical/README.md)).

**Post-run tools (API side, no GPU):**

| Feature | Endpoint | Module |
|---|---|---|
| Inspect a spot | `POST /optical/runs/{id}/probe` | [`optical/probe.py`](../backend/app/services/optical/probe.py) |
| Measure an area (+ CSV) | `POST /optical/runs/{id}/zonal` | [`optical/zonal.py`](../backend/app/services/optical/zonal.py) |
| Where to doubt the map | `GET /optical/runs/{id}/trust` | [`optical/trust.py`](../backend/app/services/optical/trust.py) |
| Places that look similar to the model | `POST /optical/runs/{id}/similar` | [`optical/similar.py`](../backend/app/services/optical/similar.py) |
| Download GIS bundle | `POST /artifacts/{id}/download` | [`optical/bundle.py`](../backend/app/services/optical/bundle.py) |

---

## 10. Evidence, retrieval and chat

### 10.1 The scene record

Both pipelines end in a **scene record** stored in `scene_evidence_records` (and as an S3 artifact): a bounded, typed summary of what the system is allowed to say about the scene — measurements, fitted thresholds and whether they were rejected, coverage, caveats, and pointers to the artifacts behind each number. Chat never reads raw rasters; it reads the record and retrieved patches.

### 10.2 Chat protocol

`POST /conversations/{id}/stream` returns **NDJSON** events: `conversation`, `status`, `citations`, `text`, then `done` or `error`. Conversations are scoped to a project and optionally a scene; scope cannot be changed after creation (enforced by a trigger).

```mermaid
flowchart TB
    Q["Question"] --> P{"Pipeline of the scene?"}
    P -->|SAR| I["Intent policy<br/>chat_policy.py"]
    I -->|"count / presence / location"| N["Refuse with reason:<br/>no detector has run"]
    I -->|"description / environment"| REC["Scene record + overview"]
    I -->|"visual evidence"| RET["Qdrant search<br/>scoped to the scene"]
    REC & RET --> LLM["InternVL2.5 via vLLM<br/>evidence in the prompt"]
    LLM --> CITE["Answer + numbered citations"]

    P -->|Optical| OI{"Intent"}
    OI -->|"about the map / a spot / an area"| DET["Deterministic answer<br/>optical_chat · selection_chat"]
    OI -->|"about the references"| LEARN["Curated corpus<br/>optical_learn (no model)"]
    OI -->|"how to cite"| CT["Credit lines + APA/BibTeX<br/>optical_cite"]
    OI -->|"anything else"| FB["Fallback model"] --> CHK{"verify_fallback_text<br/>numbers & claims match record?"}
    CHK -->|yes| CITE
    CHK -->|no| FIX["Fixed safe reply"]
    DET & LEARN & CT --> CITE
```

Key modules:

| Module | Role |
|---|---|
| [`processing/chat_policy.py`](../backend/app/services/processing/chat_policy.py) | Pure, tested policy deciding which kind of evidence may answer a SAR question; a similar patch is never promoted to an object fact |
| [`processing/query_router.py`](../backend/app/services/processing/query_router.py) | Macro/micro routing and retrieval-score checks (absolute floor, steep drop-off) |
| [`processing/cited_text.py`](../backend/app/services/processing/cited_text.py) | Sentences that carry their sources; numbering in order of first use |
| [`processing/optical_chat.py`](../backend/app/services/processing/optical_chat.py) | Deterministic optical answers, fallback context, and the fallback text check |
| [`processing/optical_selection_chat.py`](../backend/app/services/processing/optical_selection_chat.py) | Questions about a selected spot or outlined area |
| [`processing/optical_learn.py`](../backend/app/services/processing/optical_learn.py) + [`optical/corpus_data.py`](../backend/app/services/optical/corpus_data.py) | Answers from a curated set of reference notes, each checked against its live source; never from a model |
| [`processing/optical_cite.py`](../backend/app/services/processing/optical_cite.py) + [`optical/citation_data.py`](../backend/app/services/optical/citation_data.py) | Credit lines, methods sentence and references as the sources themselves word them |

### 10.3 Caching

Redis holds **derived, tenant-scoped** entries only — query embeddings, retrieval results, RAG context, overview responses — each with a TTL (`M5_*_TTL_SECONDS`) and versioned by `M5_QDRANT_INDEX_VERSION`. A cache miss is always correct, just slower.

---

## 11. Where data lives

| Store | Holds | Authority | Loss impact |
|---|---|---|---|
| **Postgres** (Supabase) | Users/profiles, projects, scenes, upload plans, jobs, tasks, dispatches, events, artifacts index, patches, evidence records, conversations, messages | **Authoritative** | Data loss — back up |
| **Object store** (S3 / MinIO) | Source archives, VRTs, COGs, previews, overview JPEGs, GIS bundles, scene-record JSON | Authoritative for bytes, indexed from `scene_artifacts` | Scenes need reprocessing |
| **Qdrant** | `sar_patches` (SARCLIP), `optical_patches` (64-d window vectors) with user/project/scene payloads | Derived | Rebuild with `POST /scenes/{id}/reprocess` |
| **Redis** | Streams, rate-limit counters, chat caches | Derived | Work is delayed, not lost |
| **Worker scratch** | Per-task temp files under `M3_WORKER_SCRATCH_ROOT` | Disposable | None |
| **Box disk (outside repo)** | Model weights (`backend/models/`, ~13 GB), optical release, `.env` | Provisioned by hand | Re-provision; the deploy rsync never touches them |

Full table reference: [data-model.md](data-model.md).

---

## 12. Models and GPU budget

| Model | Purpose | Runs in | Precision on T4 |
|---|---|---|---|
| SARCLIP GeoRS ViT-L/14 | SAR patch embeddings for retrieval | GPU worker (`sar_env`) | fp16/fp32 |
| BigEarthNet ResNet50 | Land-cover *context* for SAR (reported with domain caveats) | CPU worker | fp32 |
| InternVL2.5-2B (SARChat) | Narration of SAR evidence; optical fallback | vLLM container | `--dtype half`, eager |
| OlmoEarth v1.2 Base + Raikou India LULC head | Optical 5-class land cover, embeddings | Optical worker (`olmoearth_env`, Python 3.12) | fp16 AMP with fp32 parity checked |

Measured SAR requirements: **~9.6 GB VRAM** peak across the SAR models, **~10 GB RAM**, **~55 GB disk**. On the 16 GB T4, vLLM is capped at ~55 % GPU memory and runs one sequence at a time; the API embeds chat queries with SARCLIP on the **CPU** so it does not hold a second copy on the GPU; the optical worker releases its CUDA cache after each run.

---

## 13. Deployment topology

```mermaid
flowchart TB
    subgraph Vercel
        SPA["React SPA<br/>www.raikou.site"]
    end
    subgraph Box["GPU box — g4dn.2xlarge · 1× T4 · api.raikou.site"]
        NG["nginx :80/443<br/>/api → :8000"]
        API["sar-backend.service<br/>uvicorn :8000"]
        DSP["raikou-outbox-dispatcher.service"]
        CPU["raikou-worker-cpu@N"]
        GPU["raikou-worker-gpu@0"]
        OPT["raikou-worker-optical@0"]
        VL["sarchat-vllm.t4.service<br/>docker :8001 (localhost)"]
        RD[("Redis (local)")]
        QD[("Qdrant (local)")]
    end
    SB[("Supabase")]
    S3[("AWS S3")]

    SPA -->|"HTTPS · Vercel rewrites /api/*"| NG --> API
    API --> RD & QD & VL & SB & S3
    DSP --> SB & RD
    CPU & GPU & OPT --> RD & SB & S3
    CPU --> QD
```

- **Frontend** deploys from `main` through Vercel ([`frontend/vercel.json`](../frontend/vercel.json)), which rewrites `/api/*`, `/healthz` and `/readyz` to the box so the browser calls the API on its own origin.
- **Backend** deploys with [`deployment/deploy-from-github.sh`](../deployment/deploy-from-github.sh): clone → validate config against the live `.env` → stop → back up → rsync (never touching `.env`, `sessions/`, `models/`) → install → apply idempotent migrations → restart → print `/healthz`, `/readyz` and vLLM status, plus a one-line rollback to the backup.
- **Schema** changes are applied to Supabase from [`supabase/migrations`](../supabase/migrations) **before** deploying code that needs them.
- A local, all-in-one equivalent is [`docker-compose.yml`](../docker-compose.yml) (MinIO instead of S3, optional `gpu` and `release` profiles).

Details and runbooks: [deployment.md](deployment.md).

---

## 14. Reliability and failure modes

| Failure | What happens | Recovery |
|---|---|---|
| Worker crash / spot interruption mid-stage | Stream entry stays pending; Postgres lease expires | Another worker `XAUTOCLAIM`s and re-runs the stage from S3 inputs |
| Redis lost | Streams and caches gone | Dispatcher republishes unsettled dispatches from Postgres; caches refill |
| Qdrant lost | Retrieval returns nothing | Reprocess scenes (`/scenes/{id}/reprocess`) to rebuild vectors |
| vLLM down | SAR narration unavailable | Chat reports the outage; deterministic optical answers unaffected |
| Copernicus slow / 5xx | `fetch_source` retries with backoff; download resumes by range | After max attempts, job fails with a user-facing code |
| Wrong product or bad archive | `validate_upload` rejects; DB constraints repeat product-type/polarisation checks | User sees the reason; nothing reaches `ready` |
| Scattering fit implausible | Fit rejected, fixed thresholds used | Recorded in the scene record and stated in chat |
| GPU memory tight on the T4 | Optical stage releases its CUDA cache after every run; vLLM is capped below the full card | Failed attempts retry up to the task limit |
| Bad deploy | Pre-flight config check stops it before the service stops | Rollback line printed by the deploy script |

---

## 15. Security

- **Secrets** live only in `backend/.env` on the box and in Vercel env vars. The browser gets the Supabase anon key and API URL only. Keys, `.pem` files and AWS CSVs are git-ignored by pattern.
- **Authorisation** is enforced twice: ownership checks in every route and row-level security in Postgres.
- **Object access** is by short-lived presigned URLs; previews are one-time display grants (`ARTIFACT_PREVIEW_TTL_SECONDS`, 90 s).
- **Upload hardening**: zip-bomb limits (entries, ratio, uncompressed size), key/content-type validation, multipart checksums.
- **Outbound fetches** to Copernicus follow redirects only to allow-listed hosts.
- **HTTP hardening**: body cap, rate limits, strict CSP and security headers at nginx and in middleware, exact CORS origins in production.
- **Metrics** require `METRICS_TOKEN` unless the endpoint is only on a private network.

---

## 16. Observability

| Signal | Where |
|---|---|
| Liveness | `GET /healthz` (also `/api/healthz`, `/api/v1/healthz`) |
| Readiness | `GET /readyz` — config, Supabase schema, Redis, storage and Qdrant reachable |
| Metrics | `GET /metrics` (Prometheus text, token-protected) — request counts, rejections, rate-limit errors |
| Logs | Structured JSON (`LOG_JSON=true`) with `X-Request-ID`; `journalctl -u <service>` on the box |
| Job history | `processing_job_events` per job, exposed in the UI |

---

## 17. Limits and quotas

| Limit | Default | Setting |
|---|---|---|
| API request body | 4 MiB | `MAX_API_REQUEST_BYTES` |
| Upload archive | 20 GiB | `UPLOAD_MAX_ARCHIVE_BYTES` |
| SAR subset resolution | 10 m (fixed) | `COPERNICUS_SUBSET_METRES_PER_PIXEL` |
| Optical box side (single date) | 24 km | `OPTICAL_MAX_SIDE_KM_SINGLE` |
| Optical processing units | 500 / user / month; 6000 global | `OPTICAL_PU_BUDGET_PER_USER_MONTH`, `OPTICAL_PU_GLOBAL_MONTH_CAP` |
| Task attempts | 5 | `M3_TASK_MAX_ATTEMPTS` |

All settings: [configuration.md](configuration.md).

---

## 18. Key engineering decisions

**Radiometry is explicit, never assumed.** An uploaded SAFE ships raw amplitude that becomes sigma0 only after applying the calibration and noise lookup tables beside it. A Copernicus subset arrives already calibrated. Sending one down the other's path destroys the data silently: `10·log10(x + 1)` is right for amplitude in the hundreds and collapses sigma0 below 1 into flat grey. The form is recorded on the artifact and branched on.

**Fitted thresholds are checked before they are trusted.** Textbook C-band levels put 0.1 % of a monsoon coastal scene in the water class against an independent estimate of 36 %, so thresholds are fitted per scene. But a small AOI may contain one surface, and Otsu will still split noise. When the fitted water threshold is brighter than built-up, the fit is rejected and fixed levels are used.

**The area of interest selects; it does not crop.** Sentinel-1 GRD comes as ~250×170 km frames. The box picks the frame; Sentinel Hub renders the box. Pixel size stays at 10 m, because the land-cover model expects 120 px at 10 m and a coarser subset would give confident nonsense.

**Failure is made visible.** A wrong product type once reached `ready` with every evidence block silently absent. Product type and polarisation are now locked server-side, repeated as database constraints, and the archive layout is verified before acceptance; `finalize` refuses a scene with missing artifacts.

**Outbox + streams instead of a task framework.** Postgres already had to be the source of truth for job state the UI shows. Writing the job and its dispatch in one transaction removes the dual-write problem; Redis Streams give cheap fan-out per hardware class without making the broker authoritative.

**Code writes the optical answers.** The optical map has exact numbers on disk; a language model can only lose precision. Deterministic answers cover the supported intents, and the fallback model's text is checked against the record before it is shown.

**Separate venv for the optical model.** OlmoEarth needs Python 3.12 and a newer torch than the SAR stack. Isolating it in its own execution class and venv avoids a dependency fight on one box.

---

## 19. What it will not do

- **Count ships or objects.** No validated detector has run. That is an absence of evidence, not evidence of absence.
- **Name a land use from SAR.** Paddy, mangrove and plantation can share a scattering mechanism.
- **Treat similarity as identity.** A neighbour in embedding space is a similar-looking patch, not proof of its content.
- **Report optical "accuracy".** It reports agreement with WorldCover-derived labels, which are themselves ~77 % accurate.
- **Pretend a small scene is a large one.** Where a subset cannot support a fit, it says which numbers it fell back to.

---

## 20. Glossary and milestone names

Code, migrations and settings are prefixed with the milestone that introduced them.

| Tag | Milestone | Introduced |
|---|---|---|
| M1 | Identity and data model | Supabase auth, profiles, projects, scenes |
| M2 | Uploads | Upload plans, presigned multipart, dispatch outbox |
| M3 | Durable pipeline | Jobs, tasks, Redis Streams workers, stage graph |
| M4 | Workspace | Workspace views, previews, reprocess, retry |
| M5 | Scoped evidence chat | Evidence search, NDJSON chat, message modes, caches |
| M6 | Release hardening | Body cap, rate limits, headers, metrics, startup validation |
| M7 | Copernicus acquisitions | CDSE search and full download |
| M8 | AOI subset mode | Sentinel Hub 10 m subsets |
| M9 | Optical | Sentinel-2 runs, OlmoEarth LULC, optical chat and tools |

| Term | Meaning |
|---|---|
| SAFE | ESA's Sentinel product archive format |
| GRD | Ground Range Detected — the Sentinel-1 product Raikou ingests |
| sigma0 (σ⁰) | Calibrated radar backscatter coefficient |
| AOI | Area of interest — the box drawn on the map |
| PU | Sentinel Hub processing unit (billing unit for the Process API) |
| Scene record | The bounded summary of what may be said about a scene |
| Execution class | `cpu`, `gpu` or `optical` — which worker pool runs a stage |
