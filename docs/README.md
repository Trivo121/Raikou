# Raikou documentation

Start with the [project README](../README.md) for what Raikou is. These pages go deeper.

| Page | Read it when you want to… |
|---|---|
| [**System design**](system-design.md) | Understand how the whole system works: components, pipelines, job system, chat, storage, deployment, failure modes and the decisions behind them |
| [API reference](api-reference.md) | Call or change an endpoint |
| [Data model](data-model.md) | Understand or change tables, enums, RPCs, storage keys, vector collections |
| [Configuration](configuration.md) | Set an environment variable or find what a setting does |
| [Development guide](development.md) | Run it locally, run tests, find your way around the code, follow conventions |
| [Deployment](deployment.md) | Ship the frontend or backend, roll back, check health |

## Runbooks and component docs

| Doc | Covers |
|---|---|
| [`backend/README.md`](../backend/README.md) | Backend package layout and entry points |
| [`frontend/README.md`](../frontend/README.md) | Frontend layout, routes and scripts |
| [`supabase/README.md`](../supabase/README.md) | Applying and writing migrations |
| [`deployment/optical/README.md`](../deployment/optical/README.md) | Optical venv, model release check, smoke test |
| [`deployment/gcp/README.md`](../deployment/gcp/README.md) | Draft GCP migration plan (not executed) |
| [`training/optical_phase0/README.md`](../training/optical_phase0/README.md) | Training the optical land-cover model on Colab |
| [`report/`](../report) | Internship project report (PDF/DOCX) and figures |

## Keeping docs current

Docs change in the same commit as the behaviour they describe. When the code and a page disagree, the code is right and the page is a bug — fix it. Each page links to the source files it summarises so drift is easy to spot.
