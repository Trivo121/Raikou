# Raikou frontend

React 18 single-page app built with Vite, MapLibre GL, TanStack Query and Tailwind. Deployed on Vercel from `main`.

## Scripts

```bash
npm install
npm run dev       # dev server, http://localhost:5173
npm run build     # production build to dist/
npm run preview   # serve the production build
```

Check map changes on `npm run build && npm run preview` — some MapLibre/bundler issues only appear in the production build.

## Configuration

Copy [`.env.example`](.env.example) to `.env.local`. Only public values belong here: `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_API_URL`.

## Routes

| Path | Page | Notes |
|---|---|---|
| `/` | `Landing` | Public |
| `/login` | `Login` | Supabase Auth |
| `/dashboard` | `Dashboard` | Projects; new project asks SAR or optical |
| `/projects/:projectId` | `ProjectWorkspace` | SAR: upload, Copernicus search, jobs, evidence chat |
| `/optical`, `/optical/:sceneId` | `OpticalPage` | Optical runs, map layers, inspector, chat, cite |

## Layout

```
src/
  App.jsx            Routes
  auth/              AuthProvider (Supabase session)
  pages/             One file per route
  components/        Map picker, upload panel, Copernicus search, job card,
                     evidence search, grounded chat, cite-this-map
  services/api.js    API client (attaches the bearer token)
  services/multipartUpload.js   Presigned multipart uploader
  store/, hooks/, utils/, styles/
```

`preview-m7.html` and `src/preview-m7.jsx` are a local preview harness for the Copernicus search panel; they are not part of the app build's routes.

## Deployment

[`vercel.json`](vercel.json) builds `dist/` and rewrites `/api/*`, `/healthz` and `/readyz` to the backend. See [docs/deployment.md](../docs/deployment.md).
