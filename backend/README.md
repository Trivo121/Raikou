# Raikou backend

FastAPI API, the durable job system, and both processing pipelines (SAR and optical). Architecture: [docs/system-design.md](../docs/system-design.md).

## Entry points

| Command | Process |
|---|---|
| `python -m uvicorn main:app --port 8000` | API ([`main.py`](main.py)) |
| `python -m app.workers.dispatcher` | Postgres outbox → Redis Streams |
| `python -m app.workers.runner --class cpu` | CPU stages |
| `python -m app.workers.runner --class gpu` | SARCLIP embedding stage |
| `python -m app.workers.runner --class optical` | OlmoEarth land-cover stage (run from the optical venv) |

## Layout

```
main.py              App, middleware, /healthz /readyz /metrics
app/
  api/routes/        HTTP routes, one module per resource
  api/deps.py        Supabase JWT auth + ownership checks
  core/              config.py (all settings), middleware, observability
  schemas/           Pydantic models for requests and responses
  services/          Domain logic: acquisitions, ingestion, processing, optical,
                     models, storage, cache, jobs, uploads
  workers/           dispatcher.py, runner.py, stages.py (SAR), optical_stages.py,
                     repository.py (all worker SQL)
scripts/             Credential checks, VRAM/token profiling, corpus verification
tests/               pytest suite and fixtures
```

## Dependencies

| File | Installs |
|---|---|
| [`requirements.txt`](requirements.txt) | Full stack: API, workers, GDAL/rasterio, torch, open_clip |
| [`requirements-api.txt`](requirements-api.txt) | API without the ML stack (also pulled into the optical venv) |
| [`../deployment/optical/requirements-optical.txt`](../deployment/optical/requirements-optical.txt) | Optical worker venv (Python 3.12) |

## Tests

```bash
python -m pytest            # from backend/
```

See [docs/development.md](../docs/development.md) for setup, and [docs/configuration.md](../docs/configuration.md) for every setting.
