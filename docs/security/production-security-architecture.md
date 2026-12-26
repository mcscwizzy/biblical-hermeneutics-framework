# Production security architecture

This document describes the security boundary for PLAISIO's web application. It
applies to the Vercel deployment and to the Docker/Compose deployment. The
application is designed as a deterministic, read-mostly Bible study workspace;
personal notes, highlights, saved studies, and map records are device-first.

## Trust boundary and runtime modes

The FastAPI application in `bhf_web/app.py` is the only HTTP application
boundary. `bhf_web/security.py` centralizes production detection, local-only
gates, response headers, origin checks, and request-size limits.

Production/deployment markers are detected from environment variables including
`VERCEL`, `AWS_LAMBDA_FUNCTION_NAME`, `K_SERVICE`, `WEBSITE_INSTANCE_ID`,
`DYNO`, `FLY_APP_NAME`, and production environment names in `BHF_ENVIRONMENT`,
`BHF_DEPLOYMENT_ENVIRONMENT`, `APP_ENV`, `ENVIRONMENT`, or `NODE_ENV`.

| Surface | Default | Local/development opt-in |
| --- | --- | --- |
| Public reader, Bible, maps, research, commentary, offline packs | Enabled | Enabled |
| Maintainer CKL editor and curation pages/APIs | Hidden (`404`) | `BHF_LOCAL_MAINTAINER_TOOLS=1` and `BHF_ENVIRONMENT=local` (or `development`/`dev`) |
| Lexicon, commentary, and debug diagnostics | Local runtime enabled | In production: `BHF_ALLOW_PRODUCTION_DIAGNOSTICS=1`; debug routes also require `BHF_DEBUG=1` |
| Naked Bible editorial preview | Not registered | `BHF_LOCAL_EDITORIAL_PREVIEW=1` on a local/development runtime without production markers |
| OpenAPI/Swagger docs | Disabled | `BHF_ENABLE_API_DOCS=1` |
| Personal notes, highlights, saved studies | Device-only (`410`) | Device-only (`410`) |
| Saved map studies and map notes | Device-only in production (`410`) | Local server API for single-user local installs |
| `/frontend` source mount | Removed | Not mounted |

The local-only gates fail closed when a production marker is present, even if a
local opt-in variable is also set. Editorial preview additionally rejects
Vercel/deployment/production markers in
`bhf_web/services/naked_bible_editorial_preview.py`.

## HTTP security controls

`SecurityHeadersMiddleware` adds headers to every HTTP response:

- `Content-Security-Policy` with `default-src 'self'`, `object-src 'none'`,
  `frame-ancestors 'none'`, `form-action 'self'`, strict `script-src 'self'
  https://cdn.apple-cloudkit.com`, `style-src 'self' 'unsafe-inline'`,
  `img-src 'self' data: blob: https:`, and `connect-src` limited to the app,
  configured remote backend origin, and the existing optional study-vault
  endpoints (OneDrive/Graph and CloudKit).
- `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: strict-origin-when-cross-origin`, and a restrictive
  `Permissions-Policy`.
- `Strict-Transport-Security` on HTTPS requests (including forwarded HTTPS).
- `Cache-Control: no-store, private, max-age=0` and `Pragma: no-cache` for
  private paths: curation, CKL editor, diagnostics/debug, editorial preview,
  private research trails/library, map studies, and map notes.

`OriginValidationMiddleware` rejects cross-origin state-changing requests
(`POST`, `PUT`, `PATCH`, `DELETE`) when an `Origin` header is present and is
neither same-origin nor an explicitly configured `BHF_CORS_ORIGINS` entry.
Missing `Origin` headers from non-browser clients remain allowed. CORS remains
explicit-origin only, with no wildcard and `allow_credentials=False`.

`RequestSizeLimitMiddleware` rejects write request bodies larger than
`BHF_MAX_REQUEST_BYTES` (default 5 MiB) with `413` before route parsing,
including chunked bodies without `Content-Length`. JSON and form parsers add
field-count/part-size bounds, and malformed JSON returns a generic `400`.

Route-level validation includes bounded `limit` query parameters on maps and
archaeology endpoints, KML journey/place/route identifier validation and
sanitized `Content-Disposition` filenames, and generic server errors that do not
echo exception detail or request content. Error logging records exception class
names at warning/error level without returning stack traces or secrets.

## Static files and packaging exposure

Only `bhf_web/static` is mounted at `/static`. The application does not serve
the repository root, Git metadata, environment files, local configuration,
databases, backups, Python package source, or research JSON outside the
explicit `/static` assets. `StaticFiles` path traversal is rejected by the
framework and covered by regression tests.

- `.gitignore`, `.dockerignore`, and `.vercelignore` exclude `.env*` (except
  `.env.example`), `local.config.json`, SQLite state, backups, logs, and local
  maintainer state. `.vercelignore` uses root-only SQLite patterns so the
  required packaged Tyndale database and compressed lexicon remain deployable.
- `vercel.json` keeps the exact `excludeFiles` boundary and explicit
  `includeFiles` for CKL, Tyndale, and public Naked Bible JSON.
- The Dockerfile runs as the non-root `bhf` user; `docker-compose.yml` adds
  `no-new-privileges:true`. For multi-user deployments, place the app behind an
  authenticated reverse proxy; local maintainer tools remain disabled unless the
  single-user maintainer explicitly opts in.

## Frontend and PWA

- Inline executable theme and runtime bootstrap scripts are externalized to
  `bhf_web/static/theme-init.js` and `bhf_web/static/runtime-config.js`. Runtime
  configuration is passed as a non-executable
  `<script id="BHFRuntimeConfig" type="application/json">` data block and parsed
  by `runtime-config.js`.
- The inline `onerror` handler on archaeology images was removed and replaced
  with an event listener added after escaped HTML insertion. External links in
  the Naked Bible catalogue accept only `http`/`https` schemes.
- Research records, notes, search queries, and catalogue text are rendered with
  text nodes or HTML escaping. Existing frontend regression tests cover unsafe
  record text; the security suite adds catalogue and template checks.
- The service worker (`CACHE_VERSION = "v79"`) bypasses caching entirely for
  editorial preview, private research trails/library, maintainer tools,
  diagnostics/debug, map studies/notes, and auth callback URLs. It skips caching
  any response with `Cache-Control: no-store` or `private` and keeps existing
  offline translations, reader chapters, and public research caches intact.
- Offline study data remains in IndexedDB/local storage on the device. Existing
  user data keys and migration paths are unchanged. Service-vault OAuth state
  and the PKCE verifier use `sessionStorage` only for the in-progress flow.

## Supply chain and CI

- Runtime Python dependencies are constrained in `pyproject.toml`; the
  application was updated to FastAPI `>=0.168.4,<1` and Starlette 1.11.x to
  clear the audited advisory set. `pip-audit --local` and `npm audit` are clean
  for the current dependency set.
- `.github/workflows/*.yml` declare top-level `permissions: contents: read` and
  pin GitHub Actions to commit SHAs (with version comments) while keeping the
  existing Validate, GUI, and research checks intact.
- `.github/dependabot.yml` adds weekly update groups for Python, npm, and
  GitHub Actions.
- `tests/test_security_hardening.py` and
  `tests/frontend/security-hardening.test.js` are wired into
  `.github/workflows/validate.yml`. They use isolated local/temporary
  environments and synthetic credentials only.
- Required owner settings (Dependabot security updates, secret-scanning
  non-provider patterns, validity checks, code scanning default setup, and
  branch protection) are listed in the findings report and cannot be changed by
  repository code.
