# Pre-Deploy Remediation: Firestore Persistence & Fresh GCP/Firebase Config

**Goal:** Resolve all remaining pre-deploy code/config issues before creating a new GCP/Firebase project for Cloud Run + Firebase App Hosting.

## Planned Scope
1. **`.gitignore` + `pyproject.toml` + `uv.lock`:**
   - Exempt `!uv.lock` from `*.lock` in `.gitignore` so GitHub/Cloud Build Docker deploys find `uv.lock`.
   - Add `google-cloud-firestore>=2.16.0` to `[project].dependencies` and lock cleanly (`uv lock` + `uv sync --dev`).
2. **`backend/storage.py` + `backend/tests/test_storage.py`:**
   - Add `FirestoreDossierStore` implementing the exact async methods as `SQLiteDossierStore` (`save_dossier`, `get_dossier`, `list_dossiers`, `list_dossier_summaries`, `delete_dossier`) using `google.cloud.firestore.AsyncClient` and `validate_dossier_id`.
   - Update `get_dossier_store()` to support `DOSSIER_STORE=firestore` (Cloud Run persistent free tier) while defaulting to `SQLiteDossierStore` locally and in isolated tests.
   - Add thorough unit tests (RED → GREEN) using mocked async Firestore collections.
3. **Clean Fresh-Project Config & Docs (`frontend/apphosting.yaml`, `frontend/.firebaserc`, `README.md`, `frontend/README.md`):**
   - Clear deleted project references (`anveshaka-508520`, deleted Cloud Run URL `anveshaka-backend-799158741877`), set `maxInstances: 1` (`minInstances: 0`) in `apphosting.yaml` for Always Free alignment, and document `DOSSIER_STORE=firestore` + `!uv.lock`.
4. **Full Verification:**
   - Run `pyright`, `pytest`, frontend tests/typecheck/lint/build, updated `Dockerfile` build/container check, and live local E2E browser check (`/`, `/reports`, `/report/[id]`).
