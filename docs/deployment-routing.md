# Frontend and backend routing

PLAISIO supports same-origin and split-host deployments for its deterministic web
application. These settings control where study-data requests go; they do not
configure or select a conversational model.

- `BHF_RUNTIME_MODE` controls UI behavior and installability.
- `BHF_BACKEND_MODE` accepts `same-origin` or `remote` and defaults to
  `same-origin`.
- `BHF_API_BASE_URL` identifies the deterministic backend only in `remote`
  mode.

## Configuration matrix

| Deployment | `BHF_RUNTIME_MODE` | `BHF_BACKEND_MODE` | `BHF_API_BASE_URL` |
|---|---|---|---|
| Vercel single service | `web` or `pwa` | `same-origin` | Unset |
| Vercel frontend + durable backend | `pwa` | `remote` | Backend public HTTPS URL |
| NAS / self-hosted PWA | `pwa` | `same-origin` | Unset |
| Local development | `web` | `same-origin` | Unset |
| Docker | `web` or `pwa` | `same-origin` | Unset |

In same-origin mode, reader requests remain relative, for example:

```text
GET /api/health
GET /api/bible/{book}/{chapter}
GET /api/study/companion-context
POST /api/study/actions
```

Remote mode joins deterministic `/api/*` requests to `BHF_API_BASE_URL`.
Frontend resources such as `/static/*`, `/manifest.webmanifest`, and `/sw.js`
remain on the frontend origin. Absolute URLs are never rewritten. A missing or
invalid remote backend URL fails closed with a configuration error.

## Vercel, NAS, and Docker

No special model or provider variables are required. A split-host deployment
may use:

```dotenv
BHF_RUNTIME_MODE=pwa
BHF_BACKEND_MODE=remote
BHF_API_BASE_URL=https://<deterministic-backend-domain>
```

Set `BHF_CORS_ORIGINS` on the backend only when a trusted frontend on another
origin must call deterministic `/api/*` routes. Same-origin deployments do not
need CORS.

## Production verification

After deployment:

1. Confirm `window.BHFRuntimeConfig.backendMode` and `apiBaseUrl` match the
   chosen deterministic topology.
2. Browse Scripture and study evidence while watching Network; no provider,
   `/ask`, completion, or presentation-inference request should occur.
3. Disconnect the network and confirm reader, Commentary, CKL/evidence,
   lexicon, notes, highlights, and installed offline packs continue to work.
