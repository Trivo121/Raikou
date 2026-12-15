# API Reference

All application routes are under **`/api/v1`** and require `Authorization: Bearer <Supabase access token>`. Every route checks that the caller owns the project, scene, job or artifact it touches. Request bodies are capped at 4 MiB; scene bytes go to object storage through presigned URLs, never through the API.

The live OpenAPI schema is served at `/api/v1/openapi.json` by any running API; locally, FastAPI's interactive docs are at `http://localhost:8000/docs`.

> Source of truth: [`backend/app/api/routes`](../backend/app/api/routes) and the Pydantic models in [`backend/app/schemas`](../backend/app/schemas). If this page and the code disagree, the code wins — please fix this page.

---

## Health

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/healthz` (also `/api/healthz`, `/api/v1/healthz`) | none | Liveness: the process accepts requests |
| GET | `/readyz` | none | Readiness: config, Supabase schema, object storage, Qdrant, Redis. `503` with an `issues` list when not ready |
| GET | `/metrics` | `METRICS_TOKEN` | Prometheus text metrics |

## Projects — [`projects.py`](../backend/app/api/routes/projects.py)

| Method | Path | Purpose |
|---|---|---|
| GET | `/projects` | List the caller's projects |
| POST | `/projects` | Create a project (SAR or optical) |
| GET | `/projects/{project_id}` | Read one project |
| PATCH | `/projects/{project_id}` | Rename / edit description |
| DELETE | `/projects/{project_id}` | Delete if no job is active (`delete_project_if_idle`) |
| GET | `/projects/{project_id}/scenes` | Scenes in a project |
| POST | `/projects/{project_id}/scenes` | Create a scene record in a project |

## Scenes — [`scenes.py`](../backend/app/api/routes/scenes.py)

| Method | Path | Purpose |
|---|---|---|
| GET | `/scenes/{scene_id}` | Read a scene |
| PATCH | `/scenes/{scene_id}` | Edit scene metadata |
| DELETE | `/scenes/{scene_id}` | `202`: queues a `cleanup_scene` job |
| GET | `/scenes/{scene_id}/artifacts` | Artifacts produced for the scene |

## Uploads (SAR, presigned multipart) — [`uploads.py`](../backend/app/api/routes/uploads.py)

| Method | Path | Purpose |
|---|---|---|
| POST | `/uploads/initiate` | Create an upload plan for a file manifest; idempotent on `client_request_id` |
| GET | `/uploads/initiation/{client_request_id}` | Recover a plan after a page reload |
| GET | `/uploads/{upload_plan_id}/status` | Plan and per-file status |
| POST | `/uploads/{upload_plan_id}/parts/sign` | Short-lived presigned URLs for parts |
| POST | `/uploads/{upload_plan_id}/complete` | Complete multipart uploads, head-check, create scene + job |
| DELETE | `/uploads/{upload_plan_id}` | Abort and clean up |

## Copernicus acquisitions (SAR) — [`acquisitions.py`](../backend/app/api/routes/acquisitions.py)

| Method | Path | Purpose |
|---|---|---|
| GET | `/acquisitions/providers` | Whether Copernicus is configured and its limits |
| POST | `/acquisitions/search` | Sentinel-1 GRD search over an AOI and date window |
| POST | `/acquisitions` | `202`: start an acquisition (`aoi_subset` or `full_frame`) |
| GET | `/acquisitions/{acquisition_id}` | Acquisition progress |

## Jobs — [`jobs.py`](../backend/app/api/routes/jobs.py)

| Method | Path | Purpose |
|---|---|---|
| GET | `/jobs/scenes/{scene_id}` | Jobs for a scene |
| GET | `/jobs/{job_id}` | One job: status, stage, progress |
| GET | `/jobs/{job_id}/events` | Paged event log (what the job card shows) |
| POST | `/jobs/{job_id}/cancel` | `202`: request cancellation |

## Workspace — [`workspace.py`](../backend/app/api/routes/workspace.py)

| Method | Path | Purpose |
|---|---|---|
| GET | `/projects/{project_id}/workspace` | Everything the project page needs in one call |
| GET | `/scenes/{scene_id}/workspace` | Scene detail: artifacts, jobs, record summary |
| GET | `/scenes/{scene_id}/evidence-record` | The scene record |
| POST | `/scenes/{scene_id}/reprocess` | `202`: rebuild derived outputs |
| POST | `/artifacts/{artifact_id}/preview` | One-time display grant (short TTL) |
| POST | `/artifacts/{artifact_id}/download` | Download grant (e.g. GIS bundle) |
| GET | `/patches/{patch_id}` | Patch detail for a citation |

## Evidence search and chat — [`evidence.py`](../backend/app/api/routes/evidence.py)

| Method | Path | Purpose |
|---|---|---|
| POST | `/search` | Scoped evidence search over a project or scene |
| POST | `/conversations` | Create a conversation (project + optional scene scope; scope is immutable) |
| GET | `/projects/{project_id}/conversations` | List conversations |
| GET | `/conversations/{conversation_id}/messages` | Paged history |
| POST | `/conversations/{conversation_id}/stream` | Ask a question; **NDJSON** stream |

### Chat stream format

One JSON object per line, each `{"type": ..., "data": ...}`:

| `type` | When | `data` |
|---|---|---|
| `conversation` | first | conversation id, project id, scene id |
| `status` | while working | `state` and a human-readable `message` |
| `citations` | before or with the answer | numbered sources (patch, measurement, artifact, reference) |
| `text` | answer body | text chunk |
| `done` | success | final message id and mode |
| `error` | failure | user-facing code and message |

## Optical — [`optical.py`](../backend/app/api/routes/optical.py)

| Method | Path | Purpose |
|---|---|---|
| GET | `/optical/providers` | Whether optical runs are enabled; budget remaining |
| POST | `/optical/search` | Sentinel-2 L2A passes over an AOI and window |
| POST | `/optical/runs` | `202`: start a run (charges processing units) |
| GET | `/optical/runs` | The caller's runs |
| GET | `/optical/runs/{scene_id}` | Run detail: layers, record, bundle |
| POST | `/optical/runs/{scene_id}/probe` | Inspect one spot |
| POST | `/optical/runs/{scene_id}/zonal` | Class statistics for a drawn area |
| GET | `/optical/runs/{scene_id}/trust` | "Where to doubt the map" layers |
| POST | `/optical/runs/{scene_id}/similar` | Windows that look similar to the model |

Optical chat (including questions about a selection, the reference corpus and how to cite the map) uses the same `/conversations/{id}/stream` endpoint; the scene's pipeline decides the handler.

## Legacy (development only)

`/ingestion`, `/processing`, `/search` are session-era prototype routes, mounted only when `ENABLE_LEGACY_SESSION_API=true`. They have no project ownership model and are never enabled in production.

## Errors

Errors use FastAPI's `{"detail": ...}` shape. Status codes: `400/422` validation, `401` missing/invalid token, `404` not found *or* not yours (ownership failures return `404` so IDs do not leak), `409` conflicting state (e.g. deleting during processing), `413` body over cap, `429` rate limited, `503` dependency unavailable.
