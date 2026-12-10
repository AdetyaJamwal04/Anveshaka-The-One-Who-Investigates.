# Anveshaka — Backend Remediation Execution Ledger (`project_audit/implemented_changes_backend.md`)

**Plan:** `docs/superpowers/plans/2026-12-05-backend-remediation.md`
**Spec:** `project_audit/all_issues_found.md`
**Scope:** All non-frontend, non-deployment issues (`S-01`–`S-05`, `B-01`–`B-15`, `A-01`–`A-12`, `T-01`–`T-03`, `D-02` backend port, `D-05` Python tooling/docs). `frontend/`, `Dockerfile`, `apphosting.yaml`, and `firebase.json` are excluded per user instruction.

## Pre-Flight Interface Rulings

1. **Task 1 (`backend/models/model.py`) -> Tasks 4, 5, 6:**
   - `get_loop_semaphore(registry: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore], limit: int = 10) -> asyncio.Semaphore`
   - `invoke_with_retry(coro_factory: Callable[[], Awaitable[T]], label: str, max_attempts: int = 5, retry_sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> T`
   - Ruling: `invoke_with_retry` raises the final exception on exhaustion (skipping retries on permanent `ValueError`/`TypeError` or 400/401/403 HTTP client errors); individual agents catch exceptions around `invoke_with_retry` where a deterministic fallback is required (`query_synthesizer`, `subquestion_generator`, `search_query_generator`, `content_processor`, `reflection`), while `report_synthesizer` propagates `RuntimeError` so error banners are never persisted to SQLite.
2. **Task 2 (`backend/storage.py`) -> Task 3 (`backend/api.py`):**
   - `validate_dossier_id(raw_id: str) -> str`, `safe_resolve_under(base_dir: str, filename: str) -> Path`, `get_default_reports_dir() -> str`, `SQLiteDossierStore.list_dossier_summaries(limit: int = 100) -> list[dict]`
   - Ruling: Remove `BaseDossierStore` single-implementation YAGNI ABC (`0` external callers) and return `SQLiteDossierStore` directly from `get_dossier_store()`.
3. **Task 6 (`backend/agents/knowledge_store.py`) -> `backend/agents/reflection.py` & `backend/graph.py`:**
   - Ruling: Delete unused `has_zero_evidence()` and `coverage_summary()` (`0` production callers) and add `seen_urls_for(sub_question_id: str) -> Set[str]` and `unique_sources_count(sub_question_id: str) -> int`, updating `test_knowledge_store.py` accordingly.
4. **Task 5 (`query_synthesizer.py`) -> Task 6 (`graph.py`):**
   - Ruling: Keep `synthesize_query(query: str) -> Optional[QuerySynthesis]` signature compatible (returns `None` on exhausted retries, raises `ValueError` on blank query), and handle `None` in `graph.py:synthesize_node` via a deterministic single-question fallback so transient LLM failures do not abort the pipeline.

---

## Execution Log

*(Appended after each task completes TDD RED→GREEN and targeted verification.)*

### Task 1: Loop-Scoped Semaphores, Shared LLM Retry Helper, & Schema/Utils Hygiene
- **Addressed:** `B-02`, `B-09`, `B-15`, `A-08`
- **Modified:** [model.py](file:///c:/Projects/Anveshaka/backend/models/model.py), [schema.py](file:///c:/Projects/Anveshaka/backend/schemas/schema.py), [utils.py](file:///c:/Projects/Anveshaka/backend/utils.py), [main.py](file:///c:/Projects/Anveshaka/backend/main.py), [test_utils.py](file:///c:/Projects/Anveshaka/backend/tests/test_utils.py), [test_model.py](file:///c:/Projects/Anveshaka/backend/tests/test_model.py)
- **Root-cause fixes:** Added loop-scoped `get_loop_semaphore` (`WeakKeyDictionary`), capped `ThrottledChat.max_retries=2` and guarded `_astream`, added shared `invoke_with_retry` (skipping permanent errors), removed unused `List` & mutable default in `schema.py`, fixed `slugify_topic` punctuation-only entity fallback, fixed `main.py` multi-word CLI arg join, and replaced tautological assertion in `test_utils.py`.
- **Verification:** `.venv\Scripts\pytest.exe backend/tests/test_model.py backend/tests/test_utils.py -v` -> `9 passed in 1.67s`.

### Task 2: SQLite Persistence Hardening, Connection Closing & Path Containment
- **Addressed:** `S-01`, `B-01`, `B-06`, `B-07`, `B-12`, `B-14`
- **Modified:** [storage.py](file:///c:/Projects/Anveshaka/backend/storage.py), [test_storage.py](file:///c:/Projects/Anveshaka/backend/tests/test_storage.py)
- **Root-cause fixes:** Added `validate_dossier_id`, `safe_resolve_under`, and `get_default_reports_dir`; removed unused `BaseDossierStore` ABC; wrapped all `sqlite3.connect(..., timeout=30.0)` handles with `contextlib.closing` and enabled `WAL` + `NORMAL` pragmas; ensured `DOSSIER_DB_PATH` does not override explicit `storage_dir` and creates parent directories; added `list_dossier_summaries` (`LENGTH(CAST(report_markdown AS BLOB))`) and NULL column guards.
- **Verification:** `.venv\Scripts\pytest.exe backend/tests/test_storage.py -v` -> `8 passed in 0.38s` (including strict `shutil.rmtree` without `ignore_errors`).

### Task 3: FastAPI Security, SSE Lifecycle, `dossier_id`, ISO Dates & Isolated API Tests
- **Addressed:** `S-01`, `S-02`, `S-04`, `B-04`, `B-05`, `B-06`, `B-08`, `B-11`, `B-12`, `D-02`, `T-01`, `T-03`
- **Modified:** [api.py](file:///c:/Projects/Anveshaka/backend/api.py), [test_api.py](file:///c:/Projects/Anveshaka/backend/tests/test_api.py)
- **Root-cause fixes:** Replaced wildcard CORS with `CORS_ORIGINS` env allowlist; unified `REPORTS_DIR` with `get_default_reports_dir()`; added API key checks to `/health/ready` (`503` when missing); emitted `dossier_id` on `POST /research` and SSE `END` events; standardized `modified` to ISO-8601 and omitted absolute server paths in `ReportSummary.path`; enforced `validate_dossier_id` + `safe_resolve_under` in `GET /reports/{filename}`; added `REQUEST_TIMEOUT` and `await`ed task cancellation in SSE stream; sanitized `500`/SSE error payloads; aligned local `__main__` default port to `8000`; isolated `test_api.py` via `tmp_path` + `monkeypatch`.
- **Verification:** `.venv\Scripts\pytest.exe backend/tests/test_api.py -v` -> `10 passed in 2.81s`.

### Task 4: Search Executor Reliability, URL Hygiene, Authority Host Check & DDG Fallback
- **Addressed:** `S-03`, `B-02`, `A-01`, `A-02`, `A-03` (authority check), `A-11`, `T-02`
- **Modified:** [search_executor.py](file:///c:/Projects/Anveshaka/backend/agents/search_executor.py), [test_search_executor.py](file:///c:/Projects/Anveshaka/backend/tests/test_search_executor.py)
- **Root-cause fixes:** Imported `TAVILY_API_KEY` from `config` and switched semaphore to `get_loop_semaphore`; restricted URLs to `http`/`https` with non-empty `netloc` and normalized scheme/host/fragments/`utm_*`; restricted `_compute_authority_score` to URL host only; changed quality ratio to `isalnum()` over non-whitespace; replaced brittle DDG regex with stdlib `HTMLParser` (`_DDGLiteParser`) + `uddg` redirect unwrapping + `min_length=60` for DDG snippets; guarded `None` response/item fields and skipped redundant `"basic"` retry when `depth == "basic"`.
- **Verification:** `.venv\Scripts\pytest.exe backend/tests/test_search_executor.py -v` -> `18 passed in 1.78s`.

### Task 5: Query Synthesizer, Sub-Question Generator & Search Query Generator Hardening
- **Addressed:** `S-05`, `A-08`, `A-09`, `A-10`, `A-12` (prompt drift), `T-03`
- **Modified:** [query_synthesizer.py](file:///c:/Projects/Anveshaka/backend/agents/query_synthesizer.py), [subquestion_generator.py](file:///c:/Projects/Anveshaka/backend/agents/subquestion_generator.py), [search_query_generator.py](file:///c:/Projects/Anveshaka/backend/agents/search_query_generator.py), [test_query_synthesizer.py](file:///c:/Projects/Anveshaka/backend/tests/test_query_synthesizer.py), [test_subquestion_generator.py](file:///c:/Projects/Anveshaka/backend/tests/test_subquestion_generator.py), [test_search_query_gen.py](file:///c:/Projects/Anveshaka/backend/tests/test_search_query_gen.py)
- **Root-cause fixes:** Separated `User Query` from system prompt and pinned `original_query` in `query_synthesizer.py` (with blank-query validation and aligned intent examples); defined `1 = highest` priority, deduplicated/dropped blanks, and capped at 6 sub-questions in `subquestion_generator.py`; early-returned `[]` on empty `sub_questions`, filtered blank/duplicate/`exclude_queries`, omitted empty `suggested_angles` block, and varied Round 2+ fallbacks in `search_query_generator.py`; migrated all three agents to shared `invoke_with_retry`.
- **Verification:** `.venv\Scripts\pytest.exe backend/tests/test_query_synthesizer.py backend/tests/test_subquestion_generator.py backend/tests/test_search_query_gen.py -v` -> `12 passed in 1.58s`.

### Task 6: Content Processor, KnowledgeStore, Reflection, Report Synthesizer & Graph Orchestration
- **Addressed:** `A-03`–`A-08`, `A-12`, `B-10`, `B-13`, `B-14`, `T-03`
- **Modified:** [knowledge_store.py](file:///c:/Projects/Anveshaka/backend/agents/knowledge_store.py), [content_processor.py](file:///c:/Projects/Anveshaka/backend/agents/content_processor.py), [reflection.py](file:///c:/Projects/Anveshaka/backend/agents/reflection.py), [report_synthesizer.py](file:///c:/Projects/Anveshaka/backend/agents/report_synthesizer.py), [graph.py](file:///c:/Projects/Anveshaka/backend/graph.py), [test_knowledge_store.py](file:///c:/Projects/Anveshaka/backend/tests/test_knowledge_store.py), [test_content_processor.py](file:///c:/Projects/Anveshaka/backend/tests/test_content_processor.py), [test_reflection.py](file:///c:/Projects/Anveshaka/backend/tests/test_reflection.py), [test_report_synthesizer.py](file:///c:/Projects/Anveshaka/backend/tests/test_report_synthesizer.py), [test_adaptive_routing.py](file:///c:/Projects/Anveshaka/backend/tests/test_adaptive_routing.py), [test_graph.py](file:///c:/Projects/Anveshaka/backend/tests/test_graph.py)
- **Root-cause fixes:** Added `seen_urls_for` / `unique_sources_count` + deduplicated/validated `add_evidence` + URL-inclusive `evidence_summary_for` and removed unused `has_zero_evidence`/`coverage_summary` in `knowledge_store.py`; sorted search results by `score` descending before `[:6]`, excluded previously seen URLs, truncated source content (`8000` chars), and filtered blank/duplicate claims in `content_processor.py`; included `Unique sources` in `_build_coverage_block` and normalized omitted/hallucinated verdicts in `reflection.py`; short-circuited empty-evidence synthesis, filtered non-text/`None` blocks in `_extract_text_content`, ensured References section, and propagated synthesis failures in `report_synthesizer.py`; added `synthesize_node` fallback, passed `seen_urls_by_sq`, fixed `rounds_executed` off-by-one and `MAX_ROUNDS` parse, cleared `dossier_id` on persistence failure, and removed duplicate CLI file write in `graph.py`.
- **Verification:** `.venv\Scripts\pytest.exe backend/tests/test_knowledge_store.py backend/tests/test_content_processor.py backend/tests/test_reflection.py backend/tests/test_report_synthesizer.py backend/tests/test_adaptive_routing.py backend/tests/test_graph.py -v` -> `34 passed in 2.16s`.

### Task 7: Repository Scripts, Python Tooling & Documentation Hygiene
- **Addressed:** `B-03`, `D-05` (Python tooling & backend docs)
- **Modified:** [my_use.py](file:///c:/Projects/Anveshaka/personal_run/my_use.py), [test_stream.py](file:///c:/Projects/Anveshaka/backend/test_stream.py), [pyproject.toml](file:///c:/Projects/Anveshaka/pyproject.toml), [pyrightconfig.json](file:///c:/Projects/Anveshaka/pyrightconfig.json), [README.md](file:///c:/Projects/Anveshaka/README.md)
- **Root-cause fixes:** Replaced broken/duplicated `personal_run/my_use.py` graph with thin wrapper calling `backend/graph.py:run_research`; renamed `test_stream` -> `stream_demo` in `backend/test_stream.py`; added `anyio` and `httpx` dev deps to `pyproject.toml`; scoped `pyrightconfig.json` to `backend/`; removed stale `backend/app.py` and `web_client.py` references from `README.md`.
- **Verification:** `runpy.run_path('personal_run/my_use.py', run_name='not_main')` -> `my_use ok`; `.venv\Scripts\pytest.exe -v` -> `91 passed in 3.25s`.

---

## Whole-Branch Code Review & Fix Pass

- **Reviewer assessment (pre-fix):** `With fixes` (`0` Critical, `4` Important, `6` Minor).
- **Important Fixes Applied (RED→GREEN TDD):**
  - `Final: fixed Important #1 (module-level AsyncTavilyClient)` — Replaced eager `tavily_client` in [search_executor.py](file:///c:/Projects/Anveshaka/backend/agents/search_executor.py) with loop-scoped `_get_tavily_client()` (`WeakKeyDictionary`), verified by `test_search_executor_uses_lazy_loop_scoped_tavily_client_and_multiloop_over_10` RED→GREEN, suite `96/96`.
  - `Final: fixed Important #2 (eager ThrottledChat import crash without GEMINI_API_KEY)` — Replaced module-level `chat` in [model.py](file:///c:/Projects/Anveshaka/backend/models/model.py) with lazy `get_chat()` and updated all 6 agents, verified by `test_api_imports_and_readiness_503_without_gemini_key` RED→GREEN, suite `96/96`.
  - `Final: fixed Important #3 (bare substring status matching in _is_permanent_error)` — Replaced bare substrings with `status_code`/`code` checks and word-boundary regex `\b(400|401|403|404)\b` in [model.py](file:///c:/Projects/Anveshaka/backend/models/model.py), verified by `test_invoke_with_retry_retries_transient_containing_4000_or_8403` RED→GREEN, suite `96/96`.
  - `Final: fixed Important #4 (multi-loop >10 contention & retry exhaustion test coverage)` — Added `test_throttled_chat_agenerate_over_10_tasks_across_event_loops` and `test_synthesize_query_returns_none_when_retries_exhausted` RED→GREEN, suite `96/96`.
- **Reviewer Declined-to-Judge Rulings:**
  - `Final: Ruling: frontend/** and Dockerfile/apphosting.yaml/firebase.json left unreviewed/untouched — excluded by user scope ("Leave the frontend and deployement for now") — frontend/deployment bugs in all_issues_found.md remain open until a dedicated frontend/deploy pass.`
  - `Final: Ruling: Live Gemini/Tavily/DDG network calls and pyright CLI check not run — offline test environment with no live API calls and pyright CLI not installed — real-provider integration and static type check unverified.`
  - `Final: Ruling: Inline [N] out-of-range citation stripping in report_synthesizer.py deferred — Task 6 scoped to deterministic ## References fallback — hallucinated inline [N] markers would rely on LLM prompt compliance.`
- **Deferred Minors:**
  - `Final: minor (deferred): Double urllib.parse.unquote after parse_qs on DDG uddg target URLs (backend/agents/search_executor.py:124-126)`
  - `Final: minor (deferred): Skip thinking blocks carrying a "text" key in _extract_text_content (backend/agents/report_synthesizer.py:83-90)`
  - `Final: minor (deferred): Sort by score descending before _dedupe_by_url in extract_evidence (backend/agents/content_processor.py:106-110)`
  - `Final: minor (deferred): Require >=3 claims & >=2 unique sources when synthesizing fallback verdict for omitted sub-questions (backend/agents/reflection.py:98-105)`
  - `Final: minor (deferred): Sort combined DB + loose .md reports by modified descending in list_reports (backend/api.py:345)`
  - `Final: minor (deferred): README.md tree indentation/round-count polish & unused import sys in backend/test_stream.py:2`

## Final Verification Snapshot

- `.venv\Scripts\pytest.exe -v` -> **`96 passed, 1 warning in 20.93s`** (`0` failures, `0` skipped)
- `.venv\Scripts\python.exe -c "import runpy; runpy.run_path('personal_run/my_use.py', run_name='not_main'); print('my_use ok')"` -> **`my_use ok`** (exit `0`)
- `git diff --name-only` -> Confirms zero modifications in `frontend/`, `Dockerfile`, `frontend/apphosting.yaml`, or `frontend/firebase.json`; no `git commit` run.

---

## Follow-Up Hardening, Priority 2 Polish & Pyright Pass (Merged & Updated)

- **Public Exposure Hardening:** Added constant-time `BACKEND_API_KEY` auth (`401` on bad/missing key, `503` fail-closed when `K_SERVICE`/`ENVIRONMENT=production`/`REQUIRE_BACKEND_AUTH=true`), bounded per-IP sliding-window rate limits (`RESEARCH_RATE_LIMIT`, `REPORTS_RATE_LIMIT`), `MAX_CONCURRENT_RESEARCH` concurrency cap, security response headers, production `/docs` toggle, and hardened non-root `uv.lock` `Dockerfile` (verified build + runtime container checks).
- **Deferred Minor Items Resolved:** Out-of-range `[N]` citation stripping and `thinking` block skip (`report_synthesizer.py`), descending `modified` archive sorting & `will_continue` SSE metadata (`api.py`), pre-dedupe descending score sorting (`content_processor.py`), `>=3` claims & `>=2` sources omitted verdict fallback (`reflection.py`), DDG double-encoded `uddg` test (`test_search_executor.py`), unused `sys` import cleanup (`test_stream.py`), `SecretStr` wrapping (`model.py`), and all 44 Pyright static typing errors fixed (`pyright>=1.1.0` added to `pyproject.toml`).
- **Updated Verification Snapshot:** `.venv\Scripts\pyright.exe` -> **`0 errors, 0 warnings`**; `.venv\Scripts\pytest.exe -v` -> **`105 passed`** (`0` failures, `0` skipped).

---

## Live Cloud Run + Firestore Deployment Pass (`anveshaka-app-261211`)

- **Firestore Persistence (`backend/storage.py`, `backend/tests/test_storage.py`, `pyproject.toml`):** Added `google-cloud-firestore>=2.16.0` and implemented `FirestoreDossierStore` with loop-scoped lazy `AsyncClient` channels and `DOSSIER_STORE=firestore` selection in `get_dossier_store()` (`107 passed` pytest, `0 errors` Pyright).
- **Cloud Build & Deployment (`uv.lock`, Cloud Run, Secret Manager, Budget Guardrail):** Exempted `!uv.lock` in `.gitignore`, provisioned `anveshaka-app-261211` (`1037044579329`), created `(default)` Native free-tier Firestore in `us-central1`, stored `GEMINI_API_KEY`/`TAVILY_API_KEY`/`BACKEND_API_KEY` in Secret Manager, deployed `anveshaka-backend` (`https://anveshaka-backend-1037044579329.us-central1.run.app`, verified `GET /health/ready` -> `200`, unauthenticated `GET /reports` -> `401`), and created a monthly `100 INR` billing budget alert (`50%`/`90%`/`100%` actual + `100%` forecasted).
