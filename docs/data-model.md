# Data Model

Postgres (Supabase) is the only source of truth. Object storage holds bytes that Postgres indexes; Qdrant and Redis hold derived data that can be rebuilt. See [system-design.md §11](system-design.md#11-where-data-lives).

Schema lives in [`supabase/migrations`](../supabase/migrations). Migrations apply **in filename order**; each is idempotent where it can be (`if not exists`, `add value if not exists`). Prefixes `m1`–`m9` name the milestone that introduced them ([glossary](system-design.md#20-glossary-and-milestone-names)).

---

## Entity overview

```mermaid
erDiagram
    profiles ||--o{ projects : owns
    projects ||--o{ scenes : contains
    projects ||--o{ upload_plans : "uploads into"
    upload_plans ||--o{ upload_plan_files : has
    scenes ||--o| scene_acquisitions : "fetched by"
    scenes ||--o{ processing_jobs : "processed by"
    processing_jobs ||--o{ processing_job_tasks : "split into"
    processing_jobs ||--o{ processing_job_events : logs
    processing_jobs ||--o{ processing_job_dispatches : "outbox (job)"
    processing_job_tasks ||--o{ processing_task_dispatches : "outbox (task)"
    scenes ||--o{ scene_artifacts : produces
    scenes ||--o{ patches : "tiled into"
    scenes ||--o{ scene_evidence_records : summarised
    projects ||--o{ conversations : has
    conversations ||--o{ messages : contains
```

## Tables

| Table | Milestone | Holds |
|---|---|---|
| `profiles` | M1 | One row per Supabase user, created by the `handle_new_user` trigger |
| `projects` | M1 | User-owned containers; an optical project is marked in its description ([`optical/project.py`](../backend/app/services/optical/project.py)) |
| `scenes` | M1 | One satellite scene or optical run; `metadata.pipeline = "optical"` selects the optical stage graph, otherwise SAR; lifecycle `status` |
| `upload_plans`, `upload_plan_files` | M2 | Multipart upload plans, per-file part size, checksum mode, lease and terminal state |
| `processing_job_dispatches` | M2 | Outbox rows that bootstrap a job |
| `processing_jobs` | M3 | One run of a pipeline over a scene: kind, status, current stage, progress, attempts |
| `processing_job_tasks` | M3 | One stage execution: stage, execution class, lease owner/expiry, attempt, result |
| `processing_task_dispatches` | M3 | Outbox rows the dispatcher publishes to Redis Streams |
| `processing_job_events` | M3 | Append-only, user-visible job history |
| `scene_artifacts` | M3 | Index of every object written to storage: kind, key, size, checksum, status |
| `patches` | M3 | Patch geometry and preview keys; the citation target for SAR evidence |
| `scene_evidence_records` | M5 | Versioned scene record; older versions marked `superseded` |
| `conversations`, `messages` | M5 | Scoped chat; message `mode` records which handler answered |
| `scene_acquisitions` | M7/M8/M9 | Provider fetch requests: Copernicus SAR (`aoi_subset` / `full_frame`) and Sentinel-2 runs, with processing-unit accounting |

## Enums

| Enum | Values |
|---|---|
| `processing_job_kind` | `process_scene`, `cleanup_scene` |
| `processing_job_status` | `queued`, `validating`, `processing`, `running`, `ready`, `succeeded`, `failed`, `cancelled` |
| `processing_job_stage` | `fetch_source`, `validate_upload`, `extract_metadata`, `build_vrt`, `build_overview`, `tile_patches`, `embed_patches`, `index_vectors`, `build_evidence`, `finalize`, `cleanup` |
| `processing_execution_class` | `cpu`, `gpu`, `optical` |
| `artifact_status` | `pending`, `available`, `failed`, `deleted` |
| `patch_status` | `pending`, `ready`, `failed`, `deleted` |
| `evidence_record_status` | `pending`, `ready`, `failed`, `superseded` |
| `conversation_status` | `active`, `archived` |
| `message_role` | `system`, `user`, `assistant` |
| `message_status` | `pending`, `streaming`, `complete`, `failed`, `cancelled` |
| `multipart_checksum_mode` | `sha256`, `server_verified` |
| `scene_acquisition_provider` | `copernicus` |
| `scene_acquisition_mode` | `aoi_subset`, `full_frame` |

The stage enum is shared by both pipelines; a test ([`test_job_stage_enum_parity.py`](../backend/tests/test_job_stage_enum_parity.py)) keeps it in step with the Python stage graphs.

## Functions (RPCs and triggers)

| Function | Used by | Does |
|---|---|---|
| `create_upload_plan_atomically` | `POST /uploads/initiate` | Plan + files in one transaction, idempotent per request id |
| `finalize_upload_plan` | `POST /uploads/{id}/complete` | Scene + job + first dispatch atomically |
| `transition_upload_plan_terminal` | uploads | Guarded terminal transitions |
| `start_scene_acquisition` | `POST /acquisitions` | Scene + acquisition + job + dispatch |
| `start_optical_acquisition` | `POST /optical/runs` | Same, plus processing-unit budget checks |
| `optical_processing_units_this_month` | optical | PU usage per user / globally |
| `fail_exhausted_job_dispatch` | dispatcher/workers | Fail a job whose retries are spent |
| `delete_project_if_idle`, `delete_scene_if_idle` | delete routes | Refuse deletes while work is active |
| `prevent_conversation_scope_change`, `sync_conversation_owner`, `sync_message_scope` | triggers | Keep chat scope and ownership consistent |
| `handle_new_user`, `set_updated_at` | triggers | Housekeeping |

Row-level security is enabled on user-facing tables; the backend uses the service role and enforces ownership in every route as well.

## Object storage layout

Worker outputs are written under

```
scenes/{owner_id}/{project_id}/{scene_id}/artifacts/{processing_job_id}/{logical_key}/{filename}
```

so one scene's outputs share a prefix and a reprocess never overwrites the previous job's files. Each object is registered in `scene_artifacts`; code refers to artifacts by **logical kind**, never by hard-coded key (optical names: [`optical/artifacts.py`](../backend/app/services/optical/artifacts.py)).

| Artifact kind (examples) | Pipeline | Content |
|---|---|---|
| `source_archive` | both | Uploaded SAFE, Copernicus subset, or Sentinel-2 date GeoTIFFs |
| VRT / calibrated rasters | SAR | GDAL VRT over measurement bands |
| overview JPEG | both | Whole-scene preview |
| patch previews | SAR | Per-patch PNG/JPEG for citations |
| `embedding_manifest` | both | What was embedded and with which model version |
| class map, probabilities, score, trust layers | optical | COGs with colour tables |
| GIS bundle | optical | Land-cover and confidence GeoTIFFs with QGIS `.qml`/`.clr` styles, WorldCover reference, previews, CSV tables |
| `scene_record` | both | The scene record JSON |

## Vector collections (Qdrant)

| Collection | Vectors | Payload |
|---|---|---|
| `sar_patches` (`QDRANT_COLLECTION`) | SARCLIP ViT-L/14 patch embeddings | `owner_id`, `project_id`, `scene_id` (required, indexed), patch id, index version |
| `optical_patches` (`OPTICAL_QDRANT_COLLECTION`) | 64-d window vectors (mean of normalised encoder tokens over a 640 m window) | `owner_id`, `project_id`, `scene_id`, window bounds |

Every query is filtered by owner and scope; bump `M5_QDRANT_INDEX_VERSION` when the payload or index layout changes.

## Redis keys

All keys start with `REDIS_KEY_PREFIX` (default `raikou:v1`).

| Purpose | Notes |
|---|---|
| Task streams (one per execution class) | Consumer groups `raikou-m3-{class}-v1` |
| Rate-limit buckets | Per client, per minute |
| Chat caches | Query embeddings, retrieval, RAG context; TTL'd and tenant-scoped |

## Adding a migration

1. Create `supabase/migrations/<UTC timestamp>_m<N>_<what>.sql`; never edit an applied migration.
2. Make it idempotent and safe to apply before the code that uses it is deployed.
3. When adding an enum value used by Python, update the Python constants and the parity test in the same change.
4. Apply it to Supabase **before** deploying backend code that depends on it.
