# Public Exposure Protection & Deployment Hardening Plan

**Goal:** Eliminate unauthenticated cost-amplification, request flooding, container-root, and proxy-exposure risks before deploying publicly, without breaking local `localhost:3000 -> 127.0.0.1:8000` dev ergonomics.

## Key Assumptions
- `BACKEND_API_KEY` is an explicit server-side secret shared between Cloud Run (`backend`) and Firebase App Hosting (`frontend` Next.js API routes — never exposed to browser clients).
- Local development stays frictionless when `BACKEND_API_KEY` is unset; however, production environments (`K_SERVICE`, `ENVIRONMENT=production`, or `REQUIRE_BACKEND_AUTH=true`) fail closed (`503`) if `BACKEND_API_KEY` is missing.
- `frontend/apphosting.yaml` keeps `BACKEND_API_KEY` documented as a Secret Manager snippet so Firebase builds do not fail before the user registers the secret in GCP Secret Manager.

## Planned File Changes
1. **`backend/api.py` + `backend/tests/test_api.py`:**
   - Constant-time (`hmac.compare_digest`) `require_api_auth` dependency (`X-API-Key` / `Authorization: Bearer`) on `/research`, `/research/stream`, `/reports`, `/reports/{filename}`, failing closed in prod/Cloud Run when unconfigured.
   - Bounded in-memory sliding-window rate limiter (`RESEARCH_RATE_LIMIT`, `REPORTS_RATE_LIMIT`) + concurrent research slot guard (`MAX_CONCURRENT_RESEARCH`, always released cleanly in `finally:`).
   - Tightened CORS methods/headers (`GET`, `POST`, `OPTIONS`; `Content-Type`, `Authorization`, `X-API-Key`) and security response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` on API routes).
   - Disable OpenAPI docs in strict/prod mode unless `ENABLE_API_DOCS=true`.
2. **`frontend/lib/backend.ts` + `frontend/app/api/**/route.ts` + `frontend/app/api/routes.test.ts` + `frontend/next.config.ts`:**
   - Shared `backend.ts` helper forwarding server-side `X-API-Key` when `process.env.BACKEND_API_KEY` is set + edge per-IP rate limiting on `/api/research/stream` + sanitized `429` SSE message.
   - Reject bare `.` filename cleanly in `/api/reports/[filename]`.
   - Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`) in `next.config.ts`.
3. **`Dockerfile` + `frontend/apphosting.yaml`:**
   - Copy `pyproject.toml`, `README.md`, `uv.lock`, and `backend/`; install non-editably; run as non-root `appuser`; add `--proxy-headers` and `HEALTHCHECK`.
   - Restrict `BACKEND_URL` availability to `RUNTIME` in `apphosting.yaml`.
4. **Verification, Git Branch & PR:**
   - Run full backend (`pytest -v`) and frontend (`npm test`, `npm run typecheck`, `npm run lint`, `npm run build`) checks.
   - Create branch `hardening/public-exposure-and-ui-redesign` (off `main`), stage & commit cleanly (verifying zero `.env` files staged), push to `origin`, and open a Pull Request against `main` via `gh pr create`.
