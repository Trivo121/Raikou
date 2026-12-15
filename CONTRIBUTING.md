# Contributing

## Workflow

1. Read [docs/system-design.md](docs/system-design.md) — especially the [design principles](docs/system-design.md#2-design-principles). They decide most review questions.
2. Set up locally with [docs/development.md](docs/development.md).
3. Make the change, with tests for any logic that decides what the system may say (policies, records, citations, thresholds).
4. Run `python -m pytest` in `backend/` and `npm run build` in `frontend/`.
5. Update the matching page in [`docs/`](docs) in the same commit.
6. Commit with a conventional subject: `feat(optical): …`, `fix(workers): …`, `docs: …`, `chore: …`.

## Where things go

| Change | Goes in |
|---|---|
| New endpoint | `backend/app/api/routes/` + schema in `backend/app/schemas/` + [api-reference.md](docs/api-reference.md) |
| New pipeline step | A stage in `backend/app/workers/stages.py` or `optical_stages.py`; enum value via a migration |
| Schema change | New file in `supabase/migrations/` + [data-model.md](docs/data-model.md) |
| New setting | `backend/app/core/config.py` + `.env.example` + [configuration.md](docs/configuration.md) |
| Server/service change | `deployment/` + [deployment.md](docs/deployment.md) |
| One-off or diagnostic script | `backend/scripts/` |

## Must not

- Commit secrets: `.env`, `*.pem`, `*.key`, AWS credential CSVs. Check `git status` before every commit.
- Commit model weights, datasets, `node_modules/`, `dist/`, virtualenvs or `.runtime/`.
- Route scene bytes through the API, or make Redis/Qdrant authoritative for anything.
- Write user-facing text that claims detections, land use from SAR, or optical "accuracy".
