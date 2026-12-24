# Phase 6D security audit and hardening findings

Audit date: 2026-12-23. Branch: `plaisio-phase6d-security-hardening`.
Scope: tracked files and Git history, web API, templates/static frontend,
service worker/PWA, Docker and Vercel packaging, Python/JavaScript
dependencies, and GitHub Actions configuration. Testing was local and isolated;
no production probing, destructive testing, or credential rotation was done.
No real credential values were found or included in this report.

## Summary

No Critical issues were confirmed. The audit confirmed and fixed production
route-isolation gaps, private-data caching, missing security headers and input
limits, dependency advisories, local file-exclusion gaps, and supply-chain
hardening items. Remaining items are owner-controlled GitHub settings and
deployment practices that repository code cannot enforce.

## Prioritized findings

### High

1. **Maintainer curation and CKL editor routes were available without a
   production gate.**
   - `GET /curation`, `/api/curation/*` (including write/import/delete), and
     `/canonical/editor*` could modify or export local study/curation state
     whenever the app was deployed, with no authentication.
   - Fixed by gating these routes behind
     `BHF_LOCAL_MAINTAINER_TOOLS=1` plus a local/development
     `BHF_ENVIRONMENT` and rejecting any production/deployment marker. Hidden
     routes return `404`; private paths receive `no-store` headers.
   - Files: `bhf_web/routes/canonical.py`, `bhf_web/routes/curation.py`,
     `bhf_web/security.py`.

2. **Map study and map note endpoints persisted and returned private records
   in production, and the service worker cached map studies.**
   - Production deployments could write/read/delete saved map studies and map
     notes through unauthenticated server routes; `GET /api/map-studies` returns
     saved `user_notes` and `map_notes` across callers on a shared instance.
   - Fixed by making `/api/map-studies*` and `/api/map-notes` device-only
     (`410`, `device_only: true`) in production while preserving the local
     single-user API. Added `no-store` handling and removed map-study caching
     from the service worker.
   - Files: `bhf_web/routes/maps.py`, `bhf_web/security.py`,
     `bhf_web/static/sw.js`.

3. **Known vulnerable Python web dependency set.**
   - `pip-audit --local` reported advisories against Starlette 0.46.2 in the
     previous FastAPI constraint (multiple 2026 PYSEC advisories affecting the
     web framework stack).
   - Fixed by updating to FastAPI 0.168.4 with Starlette 1.11.2, migrating the
     removed `add_event_handler` startup/shutdown hooks to a lifespan context,
     and updating `pyproject.toml` constraints. FastAPI 0.168 requires Python
     3.11+, so the package floor and local-development guide now state Python
     3.11+ (CI already used 3.11 and Docker uses 3.12). `pip-audit --local`
     now reports no known vulnerabilities; `npm audit` reported none.

### Medium

4. **Configured CORS deployments could fail while constructing the app.**
   - `bhf_web/app.py` referenced `CORSMiddleware` when `BHF_CORS_ORIGINS` was
     set without importing it, causing a `NameError` during `create_app()`.
   - Fixed by importing `fastapi.middleware.cors.CORSMiddleware` and adding
     cross-origin write-origin validation plus regression tests.

5. **No Content-Security-Policy or standard defensive HTTP headers; inline
   scripts and an inline event handler weakened script controls.**
   - Added `SecurityHeadersMiddleware` (strict CSP, nosniff, frame denial,
     referrer and permissions policies, HSTS on HTTPS, private-cache controls).
   - Externalized theme and runtime initialization to `theme-init.js` and
     `runtime-config.js`; moved runtime config into a JSON data block; removed
     the inline archaeology image `onerror` handler and wired a listener;
     added safe external URL filtering to the Naked Bible catalogue.
   - Files: `bhf_web/security.py`, `bhf_web/app.py`,
     `bhf_web/templates/*.html`, `bhf_web/routes/naked_bible.py`,
     `bhf_web/static/theme-init.js`, `bhf_web/static/runtime-config.js`,
     `bhf_web/static/htmx-lite.js`, `bhf_web/static/naked-bible-catalog.js`.

6. **Diagnostic and debug endpoints exposed runtime details in production.**
   - `/api/lexicon/diagnostics`, `/api/commentary/diagnostics`, and
     `/api/debug/*` could expose database paths, counts, retrieval traces, and
     raw exception details.
   - Fixed with `diagnostic_endpoint_enabled()`: local/development runtimes keep
     current behavior; production hides diagnostics unless
     `BHF_ALLOW_PRODUCTION_DIAGNOSTICS=1` explicitly authorizes them. Debug
     routes still require `BHF_DEBUG=1`; commentary diagnostics and chapter
     errors no longer return exception `detail`.
   - Files: `bhf_web/app.py`, `bhf_web/routes/commentary.py`,
     `bhf_web/routes/debug.py`, `bhf_web/security.py`.

7. **Unbounded write request bodies and inconsistent error detail exposure.**
   - Added a 5 MiB default request-size limit (`BHF_MAX_REQUEST_BYTES`) enforced
     before route parsing for both `Content-Length` and chunked bodies; malformed
     JSON now returns a generic `400`.
   - Study and commentary error paths now return generic messages and log only
     exception class names, preventing internal exception text/path disclosure.
   - Files: `bhf_web/security.py`, `bhf_web/app.py`,
     `bhf_web/services/web_helpers.py`, `bhf_web/routes/study.py`,
     `bhf_web/routes/commentary.py`.

8. **Input validation and path/filename handling in map KML endpoints.**
   - Added identifier validation and resolved-root checks for journey loading,
     place/route KML identifiers, sanitized `Content-Disposition` filenames, and
     bounded `limit` query parameters on maps/archaeology search and browse
     endpoints.
   - Files: `bhf_web/services/map_kml.py`, `bhf_web/routes/maps.py`.

9. **Service worker could cache private or explicitly non-cacheable
   responses.**
   - Navigation and asset handlers cached any successful response, and API
     caching did not inspect `Cache-Control`. Added private route bypasses
     (maintainer, diagnostics, editorial preview, private research, map
     studies/notes), `no-store`/`private` response checks, and cache version
     bump from `v74` to `v75` while retaining offline packs and data.
   - Files: `bhf_web/static/sw.js`, `bhf_web/offline.py`.

10. **Static/source exposure and local-state ignore gaps.**
    - Removed the unused `/frontend` static source mount.
    - Added `.env.*` + example allowlist, SQLite journal/backups, and backup
      patterns to ignore files; excluded Git metadata and root SQLite files from
      Vercel uploads without excluding the required typed Tyndale database or
      compressed lexicon. Docker ignore now excludes databases/backups and
      Compose sets `no-new-privileges:true`.
    - Files: `bhf_web/app.py`, `.gitignore`, `.dockerignore`, `.vercelignore`,
      `docker-compose.yml`.

11. **GitHub Actions used mutable major-version action tags and lacked
    explicit permissions.**
    - Added top-level `permissions: contents: read` to all workflows, pinned
      `actions/checkout`, `actions/setup-python`, `actions/setup-node`, and
      `actions/upload-artifact` to verified commit SHAs with version comments,
      and added `.github/dependabot.yml` for pip, npm, and Actions updates.
    - Files: `.github/workflows/*.yml`, `.github/dependabot.yml`.

### Low

12. **API schema/docs exposed by default.**
    - Disabled `/docs`, `/redoc`, and `/openapi.json` unless
      `BHF_ENABLE_API_DOCS=1` is set.

13. **Naked Bible catalogue links accepted arbitrary URL schemes.**
    - Added `safeExternalUrl()` so only `http`/`https` episode/transcript URLs
      are assigned to anchors; text remains rendered through `textContent`.

14. **Existing editorial preview gate verified.**
    - No bypass was found: the preview routes are not registered unless
      `BHF_LOCAL_EDITORIAL_PREVIEW=1` is set on a local/development runtime
      without production/deployment markers. Added production regression
      coverage.

## Owner intervention required

These are repository/account settings that code or local tests cannot change.
They were verified read-only through the GitHub API on 2026-12-23 and must be
changed by the repository owner:

- **Private vulnerability reporting:** reported `disabled`. Enable it in
  repository Security settings so `SECURITY.md` can use GitHub's private
  advisory flow; until then, reporters are directed to request a private
  channel through the maintainer's GitHub profile.
- **Dependabot security updates:** reported `disabled`. Enable in repository
  Security settings (the new `.github/dependabot.yml` covers weekly version
  updates only).
- **Secret scanning non-provider patterns:** reported `disabled`. Consider
  enabling for custom secret patterns.
- **Secret scanning validity checks:** reported `disabled`. Consider enabling.
- **Code scanning:** default setup was `not-configured` (available languages
  include Python, JavaScript/TypeScript, and Actions). Enable CodeQL/default
  code scanning if permitted by the owner's plan; no paid service was added.
- **Branch protection:** `master` was not protected. Consider requiring pull
  requests, review, passing Validate/GUI checks, and blocking force pushes.
  Required checks should not be weakened.
- **Docker/Vercel supply chain:** Dockerfile uses a floating `python:3.12-slim`
  base and unpinned OS packages fetched at build time (upstream source checkouts
  are pinned by commit/SHA). Consider digest-pinned base images and a locked
  dependency install path for production builds.
- **Public write surface / abuse controls:** public deterministic study actions,
  reader settings, translation install/download proxies, and local Docker
  single-user endpoints do not have per-user authentication or rate limiting.
  If a multi-user or high-traffic deployment is planned, add an authenticated
  edge/reverse proxy, rate limits, and shared-state controls; keep maintainer
  tools disabled in production.
- **Optional third-party browser integrations:** the CSP allows the existing
  optional CloudKit loader and OneDrive/Graph/CloudKit endpoints. If Study Vault
  cloud sync is not used in a deployment, remove those origins and the external
  script allowance to narrow policy further.

## Verification

- `tests/test_security_hardening.py`: 14 passed (covers secret/file exposure,
  ignore and tracked-file checks, production-only config, endpoint isolation,
  CSRF/origin checks, request limits, unsafe input, error sanitization,
  security headers, CSP, private response caching headers, and CI workflow pinning).
- `tests/frontend/security-hardening.test.js`: 8 passed (service-worker private
  path/no-store bypasses, template/CSP asset checks, runtime config loader,
  inline handler removal, catalogue escaping and URL-scheme filtering).
- Targeted Python regression run with four workers (`pytest -q -n 4` over the
  security suite plus affected web, Vercel, Docker, commentary, Tyndale, and
  Narrative Explorer config tests): 144 passed, 55 pre-existing skips, 4
  subtests passed.
- Frontend suite: `node --test tests/frontend/*.test.js` — 291 passed,
  including the 8 new security tests.
- Framework validation: `python tools/validate.py framework/` — 94 modules
  valid.
- Browser/GUI suites were not run in this local audit; keep browser tests
  sequential when running them in CI.
- Dependency audits: `pip-audit --local` clean after upgrading FastAPI/Starlette;
  `npm audit` clean.
- Security tests are wired into `.github/workflows/validate.yml`; the existing
  Validate, package, CKL, and Narrative Explorer checks were preserved.
