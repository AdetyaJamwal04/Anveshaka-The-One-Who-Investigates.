# Anveshaka — Calibrated Technical Audit (`project_audit/report.md`)

**Date:** 2026-12-05
**Scope:** Full-repository calibrated audit across Backend Core/API/Storage, LangGraph Agents/Models/Schemas, Next.js Frontend/Proxies/UI, Deployment Config (`Dockerfile`, `apphosting.yaml`, `firebase.json`), and Test Suites.
**Methodology:** Knowledge-graph guided mapping via `graphify-out/GRAPH_REPORT.md` (`605` nodes, `1128` edges, `39` communities; core bridge `KnowledgeStore` with `39` edges) followed by full line-by-line source inspection and baseline test/type/lint execution. No `.env` files were accessed.

---

## Baseline Verification Snapshot (Observed)

| Check | Command | Result |
|---|---|---|
| Backend tests | `.venv\Scripts\pytest.exe -v` | **51 passed** (`3.31s`, `1` Starlette `httpx` deprecation warning) |
| Frontend TypeScript | `npx tsc --noEmit` (in `frontend/`) | **0 errors** |
| Frontend ESLint | `npm run lint` (in `frontend/`) | **Failed (exit 1)**: `2` errors (`Navbar.tsx:21`, `jest.config.js:1`), `3` warnings (`research/page.tsx:27`, `Navbar.tsx:10`, `PipelineTracker.tsx:17`) |
| Frontend `npm test` | `npm test -- --watchAll=false` | **Failed (exit 1)**: Missing `"test"` script in `frontend/package.json` |
| Frontend Jest (direct) | `npx jest --no-cache` (in `frontend/`) | **1 passed** (`PipelineTracker.test.tsx`, `1` test total) |
| Python static checks | `pyright` / `ruff` | Not installed in local environment |

---

## Severity Calibration Key

- **Critical**: Immediate security vulnerability, remote code/file exposure, or total failure of a core primary flow in normal operation.
- **High**: Security flaw (path traversal, unsafe URI/CORS), data corruption/resource leak, broken primary UI feature, or cross-layer contract break.
- **Medium**: Functional defect under edge/multi-round/error conditions, missing timeouts, state desync, deployment mismatch, or major test blind spots.
- **Low**: Minor edge-case bug, stale schema/docs, or dead/unused code with low runtime risk.

---

## 1. Security & Trust Boundaries

### [HIGH] S-01: Path Traversal in Report Retrieval & Dossier Storage
- **Locations:** `backend/api.py:L318-L348`, `backend/storage.py:L105-L107, L113-L136, L186-L200`, `frontend/app/api/reports/[filename]/route.ts:L7-L11`
- **Verified Behavior:** `filename` / `dossier_id` is passed straight into `os.path.join(REPORTS_DIR, ...)` and `os.path.join(self.storage_dir, f"{clean_id}.md")` after only `.replace(".md", "")`, without rejecting path separators or checking `realpath` containment. The Next.js proxy forwards `encodeURIComponent(filename)` without validating characters.
- **Failure Scenario:** Requests containing encoded separators (e.g., `..%5CREADME.md` on Windows or `..%2F..%2FREADME.md`) can resolve outside `REPORTS_DIR`, enabling arbitrary `.md` file reads (or deletes via `delete_dossier`). Additionally, `.replace(".md", "")` strips `.md` anywhere inside an ID rather than only as a suffix.
- **Minimal Fix:** Validate `filename` / `dossier_id` against `^[a-zA-Z0-9._-]+$` (rejecting `/`, `\`, `..`) at both the Next.js proxy (`400`) and FastAPI/storage layers, use `removesuffix(".md")`, and assert `Path(target).resolve().is_relative_to(Path(base_dir).resolve())`.

### [HIGH] S-02: Wildcard CORS Combined with Unauthenticated Cost-Amplifying Endpoints
- **Locations:** `backend/api.py:L35-L45`
- **Verified Behavior:** `CORSMiddleware` sets `allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://172.23.64.1:3000", "*"]`, `allow_methods=["*"]`, `allow_headers=["*"]`.
- **Failure Scenario:** The `"*"` wildcard nullifies the explicit allowlist (and a developer-local IP `172.23.64.1` is committed). Any third-party origin can invoke `POST /research` or `GET /research/stream` from a user's browser, triggering unbounded Gemini + Tavily API spend with no auth or rate limiting.
- **Minimal Fix:** Configure `allow_origins` from a `CORS_ORIGINS` environment variable (defaulting to localhost origins only) and remove `"*"` and `"http://172.23.64.1:3000"`.

### [MEDIUM] S-03: Unsafe URL Schemes & Uncanonicalized URLs Stored in Reports
- **Locations:** `backend/agents/search_executor.py:L24-L27, L36-L47, L207-L220`, `backend/agents/report_synthesizer.py:L53-L74`
- **Verified Behavior:** Neither `_canonicalize_url` nor `execute_and_clean_searches` enforces `http`/`https` schemes or non-empty `netloc`. `_canonicalize_url` also returns early when `not parsed.query`, leaves `#fragments` and uppercase schemes/hosts intact, and leaves trailing slashes inconsistent.
- **Failure Scenario:** Relative URLs (e.g., from DuckDuckGo Lite) or non-HTTP schemes (`javascript:`, `data:`, `file:`) can enter `SearchResult.url`, `Evidence.source_url`, and persisted Markdown citations, creating broken links or stored XSS vectors depending on downstream Markdown link rendering. Fragment/case differences also break URL deduplication.
- **Minimal Fix:** Reject URLs whose `urlparse(url).scheme` is not in `("http", "https")` or with empty `netloc`; normalize scheme/netloc to lowercase and strip fragments (`fragment=""`) in `_canonicalize_url`.

### [MEDIUM] S-04: Internal URL & Raw Exception Leakage Across Backend and Next.js SSE Proxy
- **Locations:** `backend/api.py:L138, L230`, `frontend/app/api/research/stream/route.ts:L33-L36, L52-L55`
- **Verified Behavior:** `POST /research` (`detail=str(e)`) and `research_event_generator` (`{'error': str(e)}`) bypass `global_exception_handler`'s sanitized message. `stream/route.ts:L54` exposes `${BACKEND}` URL, `err.message`, and `"Ensure uvicorn is running."` to clients.
- **Failure Scenario:** Stack/filesystem paths, internal Cloud Run/VPC addresses, or SDK error details are leaked directly to browsers.
- **Minimal Fix:** Log full tracebacks/backend URLs server-side and return generic sanitized error messages to clients.

### [MEDIUM] S-05: Untrusted User Query Embedded in System Prompt
- **Locations:** `backend/agents/query_synthesizer.py:L14-L15, L73-L74`
- **Verified Behavior:** `{query}` is formatted directly into the `("system", ...)` prompt while the `"user"` message is `"start extracting structured output."`.
- **Failure Scenario:** Blurs system/user instruction boundaries, making prompt injection via user queries easier than isolating user input in the `"user"` turn.
- **Minimal Fix:** Move `User Query: {query}` into the `"user"` message and keep `("system", ...)` static.

---

## 2. Backend Core, Persistence, Concurrency & API

### [HIGH] B-01: SQLite Connection Leak & Missing Concurrency Settings in `SQLiteDossierStore`
- **Locations:** `backend/storage.py:L56-L76, L78-L111, L113-L154, L156-L184, L186-L201`
- **Verified Behavior:** Every DB method uses `with sqlite3.connect(self.db_path) as conn:` without calling `conn.close()`, and neither `PRAGMA journal_mode=WAL` nor a busy `timeout` is configured.
- **Failure Scenario:** In Python's `sqlite3`, `with conn:` commits/rolls back transactions on exit but **does not close the connection**. Every call leaks an open file descriptor until GC runs, causing Windows file-lock issues and `sqlite3.OperationalError: database is locked` under concurrent FastAPI `asyncio.to_thread` requests.
- **Minimal Fix:** Use `contextlib.closing(sqlite3.connect(self.db_path, timeout=30.0))` (or `try...finally: conn.close()`), and enable `PRAGMA journal_mode=WAL;` and `PRAGMA synchronous=NORMAL;` in `_init_db()`.

### [HIGH] B-02: Module-Level `asyncio.Semaphore` Bound Across Event Loops
- **Locations:** `backend/models/model.py:L7`, `backend/agents/search_executor.py:L13`
- **Verified Behavior:** `LLM_SEMAPHORE = asyncio.Semaphore(10)` and `TAVILY_SEMAPHORE = asyncio.Semaphore(10)` are instantiated at module import time.
- **Failure Scenario:** In Python 3.13, when a semaphore contends (`locked() == True`), `acquire()` binds `self._loop` via `self._get_loop()`. Subsequent `asyncio.run(...)` calls or async pytest tests running on a new loop raise `RuntimeError: ... is bound to a different event loop`.
- **Minimal Fix:** Lazily look up or create a semaphore keyed by `asyncio.get_running_loop()` (e.g., via `WeakKeyDictionary`).

### [HIGH] B-03: `personal_run/my_use.py` Crashes on Import (`ModuleNotFoundError`) and Duplicates Stale Graph
- **Locations:** `personal_run/my_use.py:L16-L27, L29-L185`
- **Verified Behavior:** Adds `..` (repo root) to `sys.path` instead of `../backend`, then imports `schemas.schema`, `agents.*`, and `utils`. Also keeps an outdated copy of the graph (`MAX_ROUNDS = 3`, missing persistence and adaptive routing).
- **Failure Scenario:** Running `python personal_run/my_use.py` fails immediately with `ModuleNotFoundError: No module named 'schemas'`.
- **Minimal Fix:** Point `sys.path` to `backend/` and delegate to `backend/graph.py:run_research`.

### [MEDIUM] B-04: `REPORTS_DIR` vs `SQLiteDossierStore.storage_dir` Directory Split-Brain
- **Locations:** `backend/api.py:L268-L273`, `backend/storage.py:L44-L53`, `Dockerfile:L18-L20`
- **Verified Behavior:** `api.py` checks `os.path.isdir(ROOT_DIR/reports)` at import time and falls back to `backend/reports` if missing. `SQLiteDossierStore` always defaults to `ROOT_DIR/reports` and creates it later.
- **Failure Scenario:** In a fresh container (`reports/` excluded by `.gcloudignore`), `api.py` scans `/app/backend/reports` while `SQLiteDossierStore` reads/writes `/app/reports`, causing broken `ReportSummary.path` values and missed disk fallback files.
- **Minimal Fix:** Share a single canonical `REPORTS_DIR` helper between `api.py` and `storage.py`.

### [MEDIUM] B-05: `DOSSIER_DB_PATH` Env Var Overrides Explicit `storage_dir` & Lacks Parent `makedirs`
- **Locations:** `backend/storage.py:L51-L54`
- **Verified Behavior:** `self.db_path = os.getenv("DOSSIER_DB_PATH", os.path.join(self.storage_dir, "dossiers.db"))` ignores explicit `storage_dir` arguments whenever `DOSSIER_DB_PATH` is set, and never creates the parent directory of `DOSSIER_DB_PATH`.
- **Failure Scenario:** Tests passing `SQLiteDossierStore(storage_dir=tmp_dir)` while `DOSSIER_DB_PATH` is set write test records to the production DB; custom nested `DOSSIER_DB_PATH` paths fail in `_init_db()`.
- **Minimal Fix:** Apply `DOSSIER_DB_PATH` only when `storage_dir is None`, and ensure `os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)`.

### [MEDIUM] B-06: SSE Stream Lacks Overall Timeout, Exits `astream` Early, & Leaves Cancelled Task Unawaited
- **Locations:** `backend/api.py:L152-L249`
- **Verified Behavior:** `GET /research/stream` has no `REQUEST_TIMEOUT` (unlike `POST /research` at `L111-L121`). On `"report_markdown" in state_update`, `execute_graph()` calls `return` inside `async for` over `research_graph.astream(...)`. In `finally`, `task.cancel()` is not `await`ed and `await asyncio.sleep(0.5)` runs unconditionally.
- **Failure Scenario:** Hung streams consume worker capacity until proxy/Cloud Run kills them; premature generator return leaves `astream` unclosed; unawaited cancellation can leave cleanup incomplete or trigger unhandled task exception warnings.
- **Minimal Fix:** Wrap `execute_graph` with `asyncio.wait_for(..., timeout=REQUEST_TIMEOUT)`, break/complete naturally or close `astream`, and `await` cancelled `task` with `contextlib.suppress(asyncio.CancelledError)`.

### [MEDIUM] B-07: Retry Amplification (`5 * 11 = 55` Calls) & Semaphore Starvation in `ThrottledChat`
- **Locations:** `backend/models/model.py:L7, L13-L23`, and 5-attempt loops in all 6 LLM agents
- **Verified Behavior:** `ThrottledChat` sets `max_retries=10, timeout=120` inside `ChatGoogleGenerativeAI` and holds `LLM_SEMAPHORE` across `super()._agenerate(...)`, while every agent wraps `ainvoke` in a 5-attempt outer retry loop catching bare `Exception` (including non-retryable 400/401/403 errors). `ThrottledChat` also does not override `_astream`.
- **Failure Scenario:** Under rate limits or persistent failures, a single call can issue up to `55` attempts and pin a global semaphore slot during internal retry backoffs, stalling concurrent requests past `REQUEST_TIMEOUT`.
- **Minimal Fix:** Keep `max_retries=1` or `2` on `ChatGoogleGenerativeAI` so outer retries release `LLM_SEMAPHORE` between backoff sleeps, and skip retries on permanent client auth/validation errors.

### [MEDIUM] B-08: `report_node` Emits `dossier_id` on Save Failure & `run_research()` Double-Writes Markdown
- **Locations:** `backend/graph.py:L170-L181, L226-L238`
- **Verified Behavior:** If `save_dossier` raises (`L174-L175`), `report_node` logs a warning and still returns `dossier_id`. When run via CLI (`run_research`), `report_node` writes a timestamped file via `SQLiteDossierStore`, and `run_research` writes a second unindexed `.md` file seconds later.
- **Failure Scenario:** Callers receive a `dossier_id` that returns `404`; CLI runs create duplicate `.md` files in `reports/`.
- **Minimal Fix:** Return `"dossier_id": ""` if `save_dossier` fails, and remove the duplicate file write in `run_research()`.

### [MEDIUM] B-09: `/health/ready` Hardcodes `"llm": "configured"` Without Key Check
- **Locations:** `backend/api.py:L98-L107`, `backend/config.py:L11-L12`
- **Verified Behavior:** `readiness()` never checks `GEMINI_API_KEY` or `TAVILY_API_KEY`.
- **Failure Scenario:** Misconfigured deployments pass readiness probes with `200 OK` and fail all research calls.
- **Minimal Fix:** Verify `bool(GEMINI_API_KEY)` (and `TAVILY_API_KEY`) in `readiness()`, returning `503` when missing.

### [MEDIUM] B-10: Blocking Sync I/O in Async `/reports` Endpoints & Full-Markdown Blob Fetch on List
- **Locations:** `backend/api.py:L284-L313, L343-L345`, `backend/storage.py:L161-L181`
- **Verified Behavior:** `list_dossiers()` runs `SELECT *` loading full `report_markdown` blobs for up to 100 reports solely to compute `len(r.report_markdown.encode("utf-8"))`. `list_reports` and `get_report` perform synchronous `glob.glob`, `os.stat`, and `open().read()` directly on the asyncio event loop. Nullable DB integer columns also lack `or 0` guards when constructing `ResearchRecord`.
- **Failure Scenario:** Large report archives cause unnecessary memory/DB I/O and block SSE heartbeat yields on the event loop; NULL column values raise Pydantic `ValidationError`.
- **Minimal Fix:** Query metadata + `LENGTH(CAST(report_markdown AS BLOB))` for listings, coerce nullable columns (`row[...] or 0`), and run disk fallback I/O via `asyncio.to_thread`.

---

## 3. LangGraph Agents & Research Pipeline

### [HIGH] A-01: Unhandled `None` Values Crash `execute_and_clean_searches`
- **Locations:** `backend/agents/search_executor.py:L147-L148, L158-L159, L207-L220`
- **Verified Behavior:** `raw_results = resp.get("results", [])` fails if `resp` is `None` or `{"results": None}`. Line `L208` passes `base_score=item.get("score", 0.5)` which yields `None` when `"score": None`, crashing `_compute_authority_score` at `score += 0.3` (`TypeError`). `L211-L219` fail Pydantic validation on `None` `title`/`url`/`provider`. All of `L200-L220` is outside `try/except`, crashing `asyncio.gather(*tasks)`.
- **Minimal Fix:** Coerce `None` values safely (`resp = resp or {}`, `raw_results = resp.get("results") or []`, `float(item.get("score") or 0.5)`, `or ""`) and guard per-item conversion.

### [HIGH] A-02: DuckDuckGo Fallback Fails on Real DDG Lite HTML & Fails the 200-Char Quality Filter
- **Locations:** `backend/agents/search_executor.py:L59-L69, L106-L123, L203`
- **Verified Behavior:** `_execute_ddg_fallback` extracts only DDG Lite snippets (typically 80–180 chars), which `execute_and_clean_searches` immediately discards via `_is_low_quality_content(content, min_length=200)` (masked in `test_search_executor.py:L100` by a 420-char mock). Furthermore, `link_pattern` assumes fixed HTML attribute order, `zip(links, snippets)` misaligns whenever any row lacks a snippet, and `if "duckduckgo.com" in url: continue` drops DDG redirect links (`//duckduckgo.com/l/?uddg=...`) instead of unwrapping `uddg` while letting relative `/l/?uddg=...` paths slip through.
- **Minimal Fix:** Parse DDG Lite rows with `html.parser`, decode `uddg` redirect targets, filter to `http`/`https`, and apply a snippet-appropriate `min_length` for `provider == "duckduckgo"`.

### [HIGH] A-03: Authority Score Ignored by `content_processor` & Spoofable via URL Path/Query
- **Locations:** `backend/agents/content_processor.py:L126-L127`, `backend/agents/search_executor.py:L50-L56`
- **Verified Behavior:** `content_processor.py:L127` slices `sq_results[:6]` without sorting by `sr.score` despite the comment `"# Keep top 6 highest-quality results"`. `_compute_authority_score` runs `any(auth in lowered for auth in _AUTHORITY_DOMAINS)` on the full URL string rather than `urlparse(url).netloc`.
- **Failure Scenario:** Authority scoring has zero effect on which 6 pages reach the LLM, and URLs like `https://spam.example/?ref=arxiv.org` receive the `+0.3` authority boost.
- **Minimal Fix:** Sort `sq_results` by `r.score` descending before slicing `[:6]`, and restrict `_compute_authority_score` domain matching to `urlparse(url).netloc.lower()`.

### [HIGH] A-04: `reflection.py` Requires `>= 2 Distinct Sources` While Hiding URLs & Source Counts
- **Locations:** `backend/agents/reflection.py:L25, L30, L48-L66`, `backend/agents/knowledge_store.py:L83-L95`
- **Verified Behavior:** `reflection.py` evaluates coverage depth using `store.evidence_summary_for(sq.id)`, which formats `{e.claim} [source: {e.source_title}]` without `source_url` or unique source count (`KnowledgeStore.coverage_summary()` computes it but is unused).
- **Failure Scenario:** Distinct URLs sharing generic titles (e.g., `"Documentation"`, `""`) appear as 1 source and trigger unnecessary Round 2 searches, whereas one URL with multiple titles appears as multiple sources.
- **Minimal Fix:** Include unique source count and `source_url` (or domain + source ID) in `_build_coverage_block` / `evidence_summary_for`.

### [HIGH] A-05: Unvalidated Reflection Verdicts Bypass Coverage or Waste Round 2+
- **Locations:** `backend/agents/reflection.py:L69-L85`, `backend/graph.py:L80-L90, L131-L135`
- **Verified Behavior:** `reflect()` returns `result.verdicts` without verifying every `sq.id` in `store.sub_questions` is covered or filtering unknown `sub_question_id`s.
- **Failure Scenario:** If the LLM omits a sub-question with `0` claims, `all(v.verdict == "sufficient" for v in verdicts)` passes and skips Round 2; if it hallucinates `sq_99` with `"needs_more"`, `weak_sqs` evaluates to `[]` and loops needlessly until `MAX_ROUNDS`.
- **Minimal Fix:** Reconcile `result.verdicts` against `store.sub_questions` IDs in `reflect()` (synthesizing `"needs_more"` for omitted IDs, dropping unknown IDs).

### [HIGH] A-06: Cross-Round URL & Evidence Duplication Inflates `KnowledgeStore`
- **Locations:** `backend/agents/content_processor.py:L48-L51, L121-L146`, `backend/agents/knowledge_store.py:L49-L55`
- **Verified Behavior:** `_dedupe_by_url` only deduplicates within the current round's batch, and `KnowledgeStore.add_evidence()` unconditionally appends.
- **Failure Scenario:** Round 2 searches often return Round 1 URLs, re-extracting claims from the same pages and inflating `evidence_count()` (`>= 3` threshold) without adding new sources.
- **Minimal Fix:** Exclude URLs already recorded in `KnowledgeStore` for the same `sub_question_id` before extraction, and deduplicate in `KnowledgeStore.add_evidence`.

### [HIGH] A-07: `report_synthesizer.py` Empty-Evidence Hallucination, `None` Text Block Crash, & Unvalidated Citations
- **Locations:** `backend/agents/report_synthesizer.py:L48-L74, L77-L84, L86-L120`, `backend/graph.py:L157-L175`
- **Verified Behavior:**
  1. When `store.evidence` is empty, `synthesize_report` still prompts the LLM to generate a full cited report, inviting hallucinated claims/citations.
  2. `_extract_text_content` converts non-text dicts via `str(p)` (leaking Python dict reprs) and crashes with `TypeError` on `{"text": None}` (triggering 5 retries), ultimately returning `"# Error generating report..."` (`L120`) which `report_node` saves to SQLite as a valid dossier.
  3. Inline `[N]` citations and the References section rely purely on LLM compliance with no post-validation.
- **Minimal Fix:** Short-circuit with an explicit insufficient-evidence response when `not store.evidence`; filter non-text / `None` blocks in `_extract_text_content`; raise on synthesis failure rather than persisting an error markdown string.

### [MEDIUM] A-08: `rounds_executed` Off-by-One & `MAX_ROUNDS` Inconsistency
- **Locations:** `backend/graph.py:L37, L119, L127-L129, L165`
- **Verified Behavior:** `reflect_node` increments `round_num` (`L119`) *before* `should_continue` runs, so `report_node` (`L165`) stores `rounds_executed = 2` for a 1-round run and `3` for a 2-round run. `should_continue` also re-reads `int(os.getenv("MAX_ROUNDS", "2"))` at runtime without a `ValueError` guard.
- **Minimal Fix:** Compute `rounds_executed = max(1, state.get("round_num", 1) - 1)` in `report_node` (or increment `round_num` on Round 2+ entry) and validate `MAX_ROUNDS` once.

### [MEDIUM] A-09: `search_query_generator.py` Lacks Programmatic Dedup, Wastes Call on `[]`, & Repeats `sq.text` Fallback
- **Locations:** `backend/agents/search_query_generator.py:L79-L93, L114-L136, L138-L177`
- **Verified Behavior:** `exclude_queries` is prompt-only (never filtered in Python); `_coverage_check_and_fill` re-emits `sq.text` even if already in `exclude_queries`; `generate_search_queries([])` invokes the LLM with empty input before returning `[]`.
- **Minimal Fix:** Early-return `[]` for empty `sub_questions`, filter empty/duplicate/excluded queries programmatically, and vary Round 2+ fallback strings when `sq.text` was already searched.

### [MEDIUM] A-10: `subquestion_generator.py` Undefined `priority` Scale & Unbounded Output; `query_synthesizer.py` Fatal Failure
- **Locations:** `backend/agents/subquestion_generator.py:L7-L9, L20-L78, L132-L142`, `backend/agents/query_synthesizer.py:L69-L85`, `backend/graph.py:L54-L55`
- **Verified Behavior:** `subquestion_generator` sorts ascending by `priority` without defining the direction (`1` = highest vs `10` = highest) in its prompt, and does not filter empty text or cap sub-question count. `query_synthesizer` returns `None` on failure, raising `ValueError` in `graph.py:L55` with no fallback.
- **Minimal Fix:** Define `1 = highest priority` in the prompt, deduplicate/cap sub-questions, and add a single-question fallback if `synthesize_query` fails (or handle explicitly).

### [MEDIUM] A-11: Import-Order Dependency & Unclosed `AsyncTavilyClient` in `search_executor.py`; Alpha Filter Drops Numeric Data
- **Locations:** `backend/agents/search_executor.py:L11, L59-L84`, `backend/config.py:L8-L11`
- **Verified Behavior:** `AsyncTavilyClient()` is instantiated at import time without importing `config.py` (relying on `load_dotenv()` side effect from `config.py`). `_is_low_quality_content` uses `min_alpha_ratio=0.6` over `len(content)`, rejecting numeric benchmarks, nutrition tables, and code snippets.
- **Minimal Fix:** Pass `api_key=TAVILY_API_KEY` from `config` (or initialize lazily) and compute quality ratio using `isalnum()` over non-whitespace characters.

### [MEDIUM] A-12: Unbounded Per-Source Prompt Size in `content_processor.py`
- **Locations:** `backend/agents/content_processor.py:L54-L72, L131-L146`
- **Verified Behavior:** `_build_sources_block` injects full `sr.content` for up to 6 results with no per-source character limit, and `extract_evidence` does not drop empty or duplicate `claim` strings.
- **Minimal Fix:** Truncate each `sr.content` to a bounded character budget and skip blank/duplicate claims.

---

## 4. Cross-Layer Contracts & Frontend

### [HIGH] F-01: Markdown Reports Render Unstyled + Missing Print Banner Styles (Dead `.prose-ledger`)
- **Locations:** `frontend/app/globals.css:L104-L182`, `frontend/app/research/page.tsx:L488-L507`, `frontend/app/report/[id]/page.tsx:L248-L269`
- **Verified Behavior:** Report containers use `className="report-content"` and print banners use `print-dossier-banner`, `banner-top`, and `banner-meta` — none of which exist in `globals.css` (and there are no `@media print` rules). Meanwhile, `globals.css` defines `.prose-ledger` (`L104-L182`), which is unused everywhere.
- **Failure Scenario:** Tailwind v4 Preflight strips headings, list markers, paragraph margins, and table borders, leaving rendered research reports unstyled and print banners unstyled.
- **Minimal Fix:** Apply `prose-ledger` (extended with `ol`, `hr`, `h4-h6`) alongside `report-content`, and add `.print-dossier-banner` / `@media print` rules (or remove unused banner markup).

### [HIGH] F-02: Archive `"MD"` Download Link Saves JSON Instead of Markdown
- **Locations:** `frontend/app/reports/page.tsx:L240-L248`, `frontend/app/api/reports/[filename]/route.ts:L3-L20`
- **Verified Behavior:** `<a href="/api/reports/..." download={report.filename}>MD</a>` hits a route that always returns a JSON wrapper (`{ filename, content, ... }`) rather than `text/markdown`.
- **Failure Scenario:** Clicking "MD" downloads a `.md` file containing raw JSON.
- **Minimal Fix:** Support `?raw=1` (returning `data.content` as `text/markdown`) in `route.ts` or trigger a client `Blob` download of `content`.

### [HIGH] F-03: All SQLite-Backed Dossiers Display `"Jan 1, 1970"` in `/reports`
- **Locations:** `frontend/app/reports/page.tsx:L57-L71`, `backend/api.py:L292, L312`, `backend/graph.py:L166`
- **Verified Behavior:** `api.py:L292` returns `r.created_at` (ISO-8601 string) for SQLite rows, while `L312` returns `str(stat.st_mtime)` (Unix float string) for disk-only files. `formatDate` runs `parseFloat(timestampStr) * 1000` unconditionally.
- **Failure Scenario:** `parseFloat("2026-12-05T...")` parses `2026` -> `2026000` ms -> `"Jan 1, 1970"` for every SQLite dossier.
- **Minimal Fix:** Standardize `ReportSummary.modified` to ISO-8601 on the backend and handle both numeric epochs and ISO dates cleanly in `formatDate`.

### [HIGH] F-04: `dossier_id` Never Emitted in SSE `END` / `POST /research`, & Stale `dossierId` Not Reset
- **Locations:** `backend/api.py:L127-L130, L215-L224`, `backend/graph.py:L178-L181`, `frontend/app/research/page.tsx:L117-L121, L209-L228, L456-L481`
- **Verified Behavior:** `report_node` returns `dossier_id`, but `api.py` omits it from both `ResearchResponse` and the `"END"` SSE payload. On the frontend, `startResearch` and `"New Query"` never reset `dossierId`.
- **Failure Scenario:** `"Permanent Dossier"` never appears after a live run; once populated, starting a new run preserves the old `dossierId`.
- **Minimal Fix:** Include `dossier_id` in `backend/api.py` responses/SSE `END` payload and reset `setDossierId(null)` on new runs/resets.

### [HIGH] F-05: SSE `EventSource` Never Cleaned Up on Unmount or New Run
- **Locations:** `frontend/app/research/page.tsx:L83, L231-L245, L468-L481`
- **Verified Behavior:** `cleanupRef.current = cleanup` is stored, but `cleanupRef.current` is never invoked in a `useEffect` unmount hook, on `"New Query"`, or before starting a new query.
- **Failure Scenario:** Navigating away during a live run leaks the open SSE connection, runs state setters after unmount, and keeps backend LangGraph execution running.
- **Minimal Fix:** Clean up `cleanupRef.current?.()` on unmount, before starting a new search, and on `"New Query"`.

### [HIGH] F-06: `/api/reports` Proxy Swallows All Errors as `200 OK []`
- **Locations:** `frontend/app/api/reports/route.ts:L3-L11`, `frontend/app/reports/page.tsx:L143-L165`
- **Verified Behavior:** `route.ts` ignores `!res.ok` and catches all errors by returning `Response.json([], { status: 200 })`.
- **Failure Scenario:** Backend outages or 500s masquerade as an empty archive (`"Archive is currently empty"`), making the `"Archive Connection Unavailable"` UI unreachable (and non-array JSON responses from backend error bodies crash `.slice`/`.filter` in UI).
- **Minimal Fix:** Check `res.ok` and array shape, return `502`/`503` on failure, and add `cache: "no-store"` + timeout.

### [HIGH] F-07: Outline ToC Anchor Links Never Scroll (No Heading `id`s)
- **Locations:** `frontend/app/report/[id]/page.tsx:L45-L56, L265-L297`
- **Verified Behavior:** The Outline sidebar generates `<a href={#${h.id}}>`, but `<ReactMarkdown>` has neither `rehype-slug` nor custom heading renderers setting `id` attributes. The heading regex also matches `#` comments inside fenced code blocks.
- **Minimal Fix:** Add custom `h1`/`h2`/`h3` components (or `rehype-slug`) with a shared slugifier and skip fenced code blocks during ToC extraction.

### [HIGH] F-08: Undefined Tailwind v4 Theme Tokens (`surface-secondary`, `amber`, `amber-subtle`)
- **Locations:** `frontend/app/globals.css:L5-L29` vs `ResearchFacets.tsx:L37, L61, L88`, `LiveActivity.tsx:L62, L90`, `reports/page.tsx:L108, L150, L209-L221`, `report/[id]/page.tsx:L154, L220-L240, L288`, `ExportPdfButton.tsx:L21`, `ThemeToggle.tsx:L40`
- **Verified Behavior:** Multiple components use `bg-surface-secondary`, `bg-amber-subtle`, `text-amber`, `border-amber/30`, none of which are defined in `@theme` or `:root`/`.dark` in `globals.css`.
- **Minimal Fix:** Define `--color-surface-secondary`, `--color-amber`, and `--color-amber-subtle` in `globals.css` or map to existing tokens.

### [HIGH] F-09: `ThemeProvider` `resolvedTheme` Bug & React Hydration Mismatch
- **Locations:** `frontend/components/ThemeProvider.tsx:L18-L29, L83-L85`, `frontend/components/Navbar.tsx:L64-L74`
- **Verified Behavior:** `ThemeProvider.tsx:L83-L85` returns `"dark"` in both branches (`? "dark" : "dark"`), and initializes `theme` synchronously from `localStorage` in `useState` while `Navbar.tsx:L69` branches JSX on `resolvedTheme` without a mounted guard.
- **Failure Scenario:** Light-mode OS users with `"system"` theme get `resolvedTheme === "dark"` and broken toggle behavior; saved `"light"` preference causes a React hydration mismatch.
- **Minimal Fix:** Fix `L85` to `: "light"` and gate client-only `localStorage` / icon branching behind a `mounted` check.

### [MEDIUM] F-10: Pipeline Stage & Round Desync (`Search` Collision, Multi-Round Reset, `MAX_ROUNDS` 3 vs 2)
- **Locations:** `backend/api.py:L142-L150`, `frontend/app/research/page.tsx:L73, L97-L130, L166-L168, L220`
- **Verified Behavior:** Both `generate_queries` and `execute_searches` emit `stage: "Search"`, so completing `generate_queries` marks `"Search"` completed and `"Extract"` active before search runs. Multi-round loops never reset `"Extract"`/`"Reflect"`/`"Report"` back to `"pending"`, and frontend hardcodes `maxRounds: 3` while backend defaults to `2` (plus the `reflect_node` off-by-one emits `round_num: 2` after Round 1).
- **Minimal Fix:** Advance to `"Extract"` only after `execute_searches`, reset downstream stages when Round 2+ starts, and pass `max_rounds` from the backend.

### [MEDIUM] F-11: `"New Query"` Reset Leaves Stale Stages, Verdicts, Stats, & Error
- **Locations:** `frontend/app/research/page.tsx:L468-L481`
- **Verified Behavior:** `"New Query"` resets only `report`, `activityLog`, `subQuestions`, and `query`.
- **Minimal Fix:** Reset `stages`, `verdicts`, `stats`, `error`, `currentStage`, and `dossierId`, and abort any active SSE stream.

### [MEDIUM] F-12: Query Validation Mismatch (`< 5` / `> 1000` Chars)
- **Locations:** `frontend/app/page.tsx:L37-L44`, `frontend/app/research/page.tsx:L202-L203, L321-L334`, `backend/api.py:L251`
- **Verified Behavior:** UI allows 1–4 char and >1000 char queries that immediately fail backend/proxy validation.
- **Minimal Fix:** Enforce `5 <= trimmed.length <= 1000` in the UI inputs and submit buttons.

### [MEDIUM] F-13: Responsive/Accessibility Gaps (`PipelineTracker` Overflow, No Mobile Nav, Duplicate `<h1>`)
- **Locations:** `frontend/components/PipelineTracker.tsx:L12-L74`, `frontend/components/Navbar.tsx:L20, L30-L60`
- **Verified Behavior:** `PipelineTracker` requires `> 700px` with no `overflow-x-auto` or mobile layout; `Navbar` hides nav links under `md:flex` with no mobile menu and renders a `<h1>` wordmark alongside each page's `<h1>`, plus a non-interactive `"Provenance"` `<span>`.
- **Minimal Fix:** Add `overflow-x-auto`/responsive layout to `PipelineTracker`, switch Navbar wordmark to `<span>`, and add mobile navigation links.

### [MEDIUM] F-14: Proxy Routes Missing `res.ok` Checks, `no-store`, & Timeouts
- **Locations:** `frontend/app/api/health/route.ts:L3-L11`, `frontend/app/api/reports/route.ts:L3-L11`, `frontend/app/api/reports/[filename]/route.ts:L8-L19`
- **Verified Behavior:** `health/route.ts` ignores `!res.ok`, `reports/[filename]/route.ts` maps all non-OK backend responses to `404`, and none configure `cache: "no-store"` or `AbortSignal.timeout`.
- **Minimal Fix:** Propagate status codes accurately, set `cache: "no-store"`, and add `AbortSignal.timeout`.

### [MEDIUM] F-15: `ExportPdfButton` Pagination, Non-ASCII Filename, & Dark-Mode Variable Leakage
- **Locations:** `frontend/components/ExportPdfButton.tsx:L35-L39, L81-L111, L135-L219`
- **Verified Behavior:** `pagebreak: { mode: ["avoid-all", ...] }` can clip long tables/lists; `sanitizedTitle` strips all non-ASCII chars leaving `Anveshaka_.pdf`; `applyPrintStyles` doesn't override dark-mode CSS custom properties on `.dark <html>`; failures call blocking `window.alert()`.
- **Minimal Fix:** Drop `"avoid-all"`, provide a safe filename fallback, force light-mode CSS variable values on the clone/wrapper, and surface inline errors.

### [MEDIUM] F-16: Archive Search Filter Ignores `report.query` & Viewer Race/Double-Decode Bugs
- **Locations:** `frontend/app/reports/page.tsx:L73-L80`, `frontend/app/page.tsx:L25-L35`, `frontend/app/report/[id]/page.tsx:L22, L30-L42`
- **Verified Behavior:** `filteredReports` searches `filename` instead of `report.query`; `app/page.tsx` and `report/[id]/page.tsx` lack `useEffect` unmount/cancellation guards; `report/[id]/page.tsx:L33` calls `decodeURIComponent(filename)` on an already-decoded `useParams().id`.
- **Minimal Fix:** Include `r.query` in search filtering, add `AbortController` / `active` guards, and pass `filename` directly to `getReport`.

### [MEDIUM] F-17: ESLint Failures Blocking `npm run lint`
- **Locations:** `frontend/components/Navbar.tsx:L10, L21`, `frontend/jest.config.js:L1`, `frontend/app/research/page.tsx:L27`, `frontend/components/PipelineTracker.tsx:L17`
- **Verified Behavior:** `npm run lint` fails with 2 errors (`react/jsx-no-comment-textnodes` on `//`, `@typescript-eslint/no-require-imports` in `jest.config.js`) and 3 unused-var warnings.
- **Minimal Fix:** Fix the 2 ESLint errors (`{"//"}` or span, ESM import in `jest.config.ts`/`.mjs` or eslint override) and remove unused symbols.

---

## 5. Deployment, Config & Tooling

### [HIGH] D-01: `Dockerfile` Runs `uv pip install --system -e .` Before `README.md` / `backend/` and Ignores `uv.lock`
- **Locations:** `Dockerfile:L12-L18`, `pyproject.toml:L5`
- **Verified Behavior:** `Dockerfile` copies only `pyproject.toml` and runs `uv pip install --system -e .` before `COPY backend/`, omitting `README.md` (referenced by `pyproject.toml:5`) and `uv.lock`.
- **Minimal Fix:** Copy `pyproject.toml`, `uv.lock`, and `README.md` first, install locked non-editable dependencies (`uv sync --frozen --no-dev --no-install-project` or exported lock requirements), then copy `backend/`.

### [MEDIUM] D-02: Port Mismatch (`8080` vs `8000`) Across Backend, Proxy Routes, & README
- **Locations:** `backend/api.py:L353` (`8080`), `Dockerfile:L23, L26` (`8080`), `backend/test_stream.py:L5` (`8000`), `frontend/app/api/**/route.ts:L1` (`8000`), `README.md:L87, L121, L257` (`8000`)
- **Verified Behavior:** `python backend/api.py` binds `:8080` while frontend proxies and `test_stream.py` default to `:8000`; `README.md:257` instructs `--port 8000` for Cloud Run while `Dockerfile` exposes `8080`.
- **Minimal Fix:** Standardize local default port (e.g., `8000` when running `api.py` directly unless `PORT` is set) and align `README.md` Cloud Run instructions with `Dockerfile`.

### [MEDIUM] D-03: Firebase App Hosting & Cloud Run Timeout/Sizing Misalignment
- **Locations:** `frontend/apphosting.yaml:L3-L31`, `frontend/firebase.json:L4`, `frontend/app/api/research/stream/route.ts:L4`
- **Verified Behavior:** `export const maxDuration = 300;` is Vercel-specific and ignored by Cloud Run / App Hosting; `BACKEND_URL` has `availability: [BUILD, RUNTIME]` despite runtime-only usage; `Dockerfile` runs as `root` without `HEALTHCHECK` or `--proxy-headers`, and SQLite storage is ephemeral across Cloud Run instances.
- **Minimal Fix:** Scope `BACKEND_URL` to `RUNTIME`, configure Cloud Run request timeout >= 300s, run container as non-root with `--proxy-headers`, and note ephemeral SQLite limitation for Cloud Run.

### [MEDIUM] D-04: Broken `frontend/package.json` Test Scripts & Missing `e2e/` Directory
- **Locations:** `frontend/package.json:L5-L10, L20-L37`, `frontend/playwright.config.ts:L4`
- **Verified Behavior:** `npm test` fails (`Missing script: "test"`); `playwright.config.ts` points to `./e2e` which does not exist; `msw` and `ts-node` are installed in `devDependencies` but unused.
- **Minimal Fix:** Add `"test": "jest"` and `"typecheck": "tsc --noEmit"` scripts, and either add Playwright E2E specs in `e2e/` or remove unused Playwright/MSW boilerplate.

### [LOW] D-05: Stale Documentation, Pytest Collection Hazard, & Undeclared Python Dev Deps
- **Locations:** `README.md:L103, L172, L187` (references missing `backend/app.py`, `backend/models/web_client.py`), `backend/test_direct.py`, `backend/test_stream.py`, `pyproject.toml:L11-L25`, `pyrightconfig.json:L1-L8`, `frontend/next.config.ts:L4`
- **Verified Behavior:** `anyio` and `httpx` are used in `backend/tests/` without being declared in `pyproject.toml`; `backend/test_stream.py` defines `def test_stream()` without assertions; `next.config.ts:4` hardcodes developer LAN/WSL IPs; `pyrightconfig.json` lacks `include`/`exclude`/`typeCheckingMode`.

---

## 6. Test Coverage Gaps (Summary)

- **Backend tests (`backend/tests/`):**
  - `test_api.py` hits the real workspace `reports/dossiers.db` instead of `tmp_path` isolation, and does not test `POST /research`, `GET /research/stream`, `GET /reports/{filename}`, `503` readiness, or path traversal.
  - `test_utils.py:L21` contains a tautological assertion (`assert "impact" not in slug or "mephentermine" in slug`).
  - Zero unit tests exist for `query_synthesizer.py`, `subquestion_generator.py`, `reflection.py`, `models/model.py`, or any LangGraph nodes in `backend/graph.py`.
  - Existing agent tests only test isolated helpers (`_dedupe_by_url`, `_coverage_check_and_fill`, `_is_low_quality_content`, `_extract_text_content`) with happy-path mocks that mask real bugs (e.g., 420-char DDG mock masking the 200-char quality filter).
- **Frontend tests:** Only a single 20-line smoke test (`PipelineTracker.test.tsx`) exists; zero tests cover `lib/api.ts`, SSE parsing, Next.js API proxies, `ResearchConsole`, `ReportsArchivePage`, `ReportViewerPage`, `ExportPdfButton`, or `ThemeProvider`.
