# Configuration

The backend reads all settings from environment variables (and `backend/.env`) through Pydantic settings in [`backend/app/core/config.py`](../backend/app/core/config.py). That file holds every default, bound and validator; [`.env.example`](../.env.example) is the annotated template. The frontend reads only `VITE_*` variables ([`frontend/.env.example`](../frontend/.env.example)).

With `ENVIRONMENT=production`, startup validation refuses unsafe values (localhost CORS origins, missing Redis, plain-HTTP storage endpoints, etc.) and `/readyz` reports what is missing.

> **Never commit a real `.env`.** Server credentials (`SUPABASE_SERVICE_KEY`, `SUPABASE_DB_URL`, storage keys, Copernicus client secret) belong only in `backend/.env` on the server. The browser gets the Supabase **anon** key and the API URL — nothing else.

---

## Backend

### Core and HTTP

| Variable | Default | Meaning |
|---|---|---|
| `ENVIRONMENT` | `development` | `production` turns on strict validation |
| `PROJECT_NAME`, `API_V1_STR` | `Raikou SAR API`, `/api/v1` | Title and route prefix |
| `CORS_ORIGINS`, `CORS_ORIGIN_REGEX`, `CORS_ALLOW_CREDENTIALS` | localhost dev origins | Exact deployed frontend origins in production |
| `MAX_API_REQUEST_BYTES` | 4 MiB | Body cap; scene bytes go to storage instead |
| `API_RATE_LIMIT_PER_MINUTE`, `UPLOAD_INITIATE_RATE_LIMIT_PER_MINUTE`, `ACQUISITION_RATE_LIMIT_PER_MINUTE` | 120, 12, 20 | Redis-backed per-client limits |
| `METRICS_TOKEN` | — | Bearer token for `/metrics` |
| `LOG_JSON` | `true` | Structured logs |
| `ENABLE_LEGACY_SESSION_API` | `false` | Mounts prototype session routes; keep off |

### Data stores

| Variable | Meaning |
|---|---|
| `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` | Server-side Supabase client (auth validation, table access) |
| `SUPABASE_DB_URL` | Direct Postgres connection for the dispatcher and workers |
| `REDIS_URL`, `REDIS_KEY_PREFIX`, `REDIS_SOCKET_*` | Streams, rate limits, caches. Required in production |
| `QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_COLLECTION` | Vector store; SAR collection `sar_patches` |

### Object storage

| Variable | Meaning |
|---|---|
| `STORAGE_BACKEND` | `minio` (dev) or `s3` |
| `STORAGE_BUCKET`, `STORAGE_REGION`, `STORAGE_ENDPOINT_URL`, `STORAGE_FORCE_PATH_STYLE` | Bucket location; leave the endpoint blank for AWS S3 |
| `STORAGE_ACCESS_KEY_ID`, `STORAGE_SECRET_ACCESS_KEY`, `STORAGE_SESSION_TOKEN` | Credentials (an IAM role may supply them instead; `AWS_*` aliases accepted) |
| `STORAGE_SIGNED_URL_TTL_SECONDS`, `ARTIFACT_PREVIEW_TTL_SECONDS` | Presigned upload URL and preview grant lifetimes |
| `STORAGE_MULTIPART_CHECKSUM_MODE` | `auto`, `sha256` or `server_verified` |

### Uploads (M2)

`UPLOAD_PLAN_*` control plan leases; `UPLOAD_MULTIPART_PART_SIZE_BYTES` the part size; `UPLOAD_MAX_*` the archive, raster, metadata and zip-bomb limits (entries, central directory, uncompressed size, compression ratio).

### Durable pipeline (M3)

| Variable | Meaning |
|---|---|
| `JOB_DISPATCH_LEASE_SECONDS`, `JOB_DISPATCH_RETRY_*` | Outbox claim lease and backoff |
| `M3_OUTBOX_POLL_SECONDS` | Dispatcher idle poll |
| `M3_TASK_LEASE_SECONDS`, `M3_DISPATCH_LEASE_SECONDS` | Postgres leases |
| `M3_STREAM_BLOCK_MILLISECONDS`, `M3_STREAM_CLAIM_IDLE_MILLISECONDS` | Stream read block and `XAUTOCLAIM` idle threshold |
| `M3_WORKER_SCRATCH_ROOT` | Disposable per-task working directory |
| `M3_CPU_WORKER_CONCURRENCY`, `M3_GPU_INFERENCE_CONCURRENCY` | Parallelism; start GPU at 1 |
| `M3_TASK_MAX_ATTEMPTS` | Retries per task (default 5) |
| `M3_QDRANT_BATCH_SIZE`, `M3_MAX_PATCH_PREVIEWS` | Indexing batch and preview count |
| `M3_VLLM_*` | Narration calls made during `build_evidence` |

### Evidence chat (M5)

`M5_*_TTL_SECONDS` set cache lifetimes; `M5_SEARCH_MAX_RESULTS`, `M5_WEAK_RETRIEVAL_SCORE` shape retrieval; `M5_MAX_*` bound history, context, facts and images per prompt; `M5_OUTPUT_MAX_TOKENS`, `M5_GENERATION_TIMEOUT_SECONDS` bound generation; bump `M5_QDRANT_INDEX_VERSION` after index/payload changes.

### Copernicus (M7/M8)

| Variable | Meaning |
|---|---|
| `COPERNICUS_ENABLED`, `COPERNICUS_CLIENT_ID`, `COPERNICUS_CLIENT_SECRET` | OAuth client-credentials; blank = feature off |
| `COPERNICUS_*_URL`, `COPERNICUS_ALLOWED_REDIRECT_HOSTS` | Endpoints and redirect allow-list |
| `COPERNICUS_*_TIMEOUT_SECONDS`, `COPERNICUS_MAX_REDIRECTS`, `COPERNICUS_DOWNLOAD_MAX_RESUMES` | Network behaviour |
| `COPERNICUS_SUBSET_METRES_PER_PIXEL` | 10 m; do not raise (models expect 10 m) |
| `COPERNICUS_SUBSET_MAX_PIXELS`, `COPERNICUS_MAX_AOI_SQ_KM`, `COPERNICUS_MAX_SEARCH_DAYS`, `COPERNICUS_MAX_SEARCH_RESULTS` | Request bounds |

### Models

| Variable | Meaning |
|---|---|
| `VLLM_BASE_URL`, `SARCHAT_MODEL_ID` | OpenAI-compatible vLLM endpoint and model path |
| `SARCLIP_CHECKPOINT_PATH`, `SARCLIP_DEVICE`, `SARCLIP_BATCH_SIZE`, `PRELOAD_SARCLIP` | SAR embeddings (`SARCLIP_DEVICE=cpu` for the API on the T4 box) |
| `LAND_COVER_ENABLED`, `LAND_COVER_CHECKPOINT_DIR`, `LAND_COVER_DEVICE` | BigEarthNet land-cover context |

### Optical (M9)

| Variable | Default | Meaning |
|---|---|---|
| `OPTICAL_ENABLED` | `false` | Turns on optical search and runs |
| `OPTICAL_MAX_SIDE_KM_SINGLE`, `OPTICAL_MIN_SIDE_PX` | 24 km, 128 px | AOI bounds |
| `OPTICAL_DEFAULT_MAX_CLOUD`, `OPTICAL_MAX_SEARCH_DAYS`, `OPTICAL_MAX_SEARCH_RESULTS` | 20 % cloud | Search bounds |
| `OPTICAL_PU_BUDGET_PER_USER_MONTH`, `OPTICAL_PU_GLOBAL_MONTH_CAP` | 500, 6000 | Processing-unit budgets |
| `OLMOEARTH_LULC_RELEASE_DIR`, `OLMOEARTH_LULC_WEIGHTS`, `OLMOEARTH_LULC_AMP`, `OLMOEARTH_LULC_DEVICE` | | Model release location and precision |
| `OPTICAL_QDRANT_COLLECTION`, `OPTICAL_EMBEDDING_DIMS`, `OPTICAL_WINDOW_*` | `optical_patches`, 64 | Window embeddings |
| `OPTICAL_SIMILAR_MAX_MATCHES`, `OPTICAL_SIMILAR_CACHE_RUNS` | | "Looks similar" search |

---

## Frontend

| Variable | Meaning |
|---|---|
| `VITE_SUPABASE_URL` | Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Public anon key (never the service key) |
| `VITE_API_URL` | Backend base URL, e.g. `http://localhost:8000` |

Legacy `REACT_APP_*` names are still read for compatibility.

## docker-compose

[`docker-compose.yml`](../docker-compose.yml) reads `backend/.env` for each backend service and overrides the store URLs to point at its own Redis, MinIO and Qdrant containers. Optional root-level variables: `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `STORAGE_BUCKET`, `MODEL_ROOT`, `VLLM_*`, `PUBLIC_HOST` (release profile).
