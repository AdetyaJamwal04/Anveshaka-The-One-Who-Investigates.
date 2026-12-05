# Anveshaka — Deep Engineering Audit (`project_audit/final_findings.md`)

**Assumed load:** Web app deployed on Cloud Run + Firebase App Hosting serving multiple concurrent research streams (each run makes ~10–25 LLM + web search calls over 1–3 minutes) alongside concurrent archive reads.

**What this repo does:** Anveshaka takes a user research question, breaks it into sub-questions, searches the web with Tavily (with a DuckDuckGo fallback), extracts cited claims across 1–2 rounds using Gemini, and writes a cited Markdown dossier to SQLite and disk while streaming live progress to a Next.js web UI.

---

## Must fix

1. **Path traversal lets callers read or delete `.md` files outside `reports/`** (`backend/api.py:L318-L348`, `backend/storage.py:L105-L136, L186-L200`, `frontend/app/api/reports/[filename]/route.ts:L7-L11`)
   - **What this is:** The report fetch and dossier storage paths join a user-supplied filename or ID directly onto the `reports/` folder path.
   - **Problem:** Neither the Next.js proxy nor the Python backend rejects `/`, `\`, or `..`. On Windows or with URL-encoded slashes like `..%5CREADME.md`, `os.path.join` walks out of `reports/` and reads arbitrary `.md` files (and `.replace(".md", "")` strips `.md` in the middle of names too).
   - **Fix:** Validate `filename` / `dossier_id` against `^[a-zA-Z0-9._-]+$` (returning `400` on invalid input), use `removesuffix(".md")`, and verify `Path(target).resolve().is_relative_to(Path(base_dir).resolve())`.
   - **If we skip it:** Anyone calling the API can read Markdown files elsewhere on the server.

2. **SQLite connections leak on every call and lock under concurrent users** (`backend/storage.py:L56-L201`)
   - **What this is:** Every database helper opens `sqlite3.connect(self.db_path)` inside a `with` block.
   - **Problem:** In Python, `with sqlite3.connect(...) as conn:` commits or rolls back the transaction on exit, **not** `conn.close()`. Every read, list, save, or delete leaks an open file handle until garbage collection, and SQLite runs in default rollback mode with a 5s lock timeout, causing `database is locked` errors when concurrent requests run.
   - **Fix:** Wrap every connection with `contextlib.closing(sqlite3.connect(self.db_path, timeout=30.0))` and set `PRAGMA journal_mode=WAL;` and `PRAGMA synchronous=NORMAL;` in `_init_db()`.
   - **If we skip it:** Concurrent research runs and archive views hit `database is locked` failures and leak file descriptors.

3. **Wildcard CORS lets any external site spend your Gemini and Tavily quota** (`backend/api.py:L35-L45`)
   - **What this is:** The FastAPI CORS middleware sets which browser origins are allowed to call the API.
   - **Problem:** `allow_origins` ends with `"*"` (alongside a hardcoded developer IP `172.23.64.1`), so any website can trigger expensive `POST /research` or `GET /research/stream` calls from a visitor's browser with zero authentication or rate limit.
   - **Fix:** Remove `"*"` and `172.23.64.1`, and read allowed origins from an environment variable (`CORS_ORIGINS`) defaulting to `http://localhost:3000` and `http://127.0.0.1:3000`.
   - **If we skip it:** Anyone can abuse your deployed API keys from a third-party webpage.

4. **SQLite-stored reports all show `"Jan 1, 1970"` in the archive** (`frontend/app/reports/page.tsx:L57-L61`, `backend/api.py:L292, L312`)
   - **What this is:** The archive list returns a `modified` timestamp string per report and the frontend formats it into a human date.
   - **Problem:** SQLite records send an ISO date (`"2026-12-05T14:10:00"`), while loose `.md` files send Unix seconds (`"1764924000.0"`). The frontend runs `parseFloat(timestampStr) * 1000` on both, so `"2026-12-05T..."` parses as `2026` seconds after 1970 (`Jan 1, 1970`).
   - **Fix:** Send ISO-8601 strings for both paths in `backend/api.py:L312` and parse numeric vs ISO dates properly in `formatDate`.
   - **If we skip it:** Every saved dossier in the archive shows the wrong creation date.

5. **Markdown reports render unstyled and the `"MD"` download saves raw JSON** (`frontend/app/globals.css:L104-L182`, `frontend/app/research/page.tsx:L488-L507`, `frontend/app/report/[id]/page.tsx:L248-L269`, `frontend/app/reports/page.tsx:L240-L248`, `frontend/app/api/reports/[filename]/route.ts:L3-L20`)
   - **What this is:** Two core UI paths display rendered Markdown reports and let users download `.md` files from the archive.
   - **Problem:** Report containers use `className="report-content"` (which has no CSS rules) instead of `.prose-ledger` (defined in `globals.css` but unused), so Tailwind v4 strips all headings, lists, and table borders. Also, clicking `"MD"` in `/reports` links to `/api/reports/[filename]`, which returns JSON (`{"filename": ..., "content": ...}`), saving a JSON file named `.md`.
   - **Fix:** Add `prose-ledger` alongside `report-content`, add `@media print` / `.print-dossier-banner` styles, and return `text/markdown` when `?raw=1` is passed to `/api/reports/[filename]` (or download a client `Blob`).
   - **If we skip it:** Reports look like plain unformatted text and downloaded `.md` files are broken JSON.

6. **Live `"Permanent Dossier"` link never works, SSE streams leak on navigation, and `/api/reports` hides outages** (`backend/api.py:L127-L130, L215-L224`, `frontend/app/research/page.tsx:L83, L117-L121, L231-L245`, `frontend/app/api/reports/route.ts:L3-L11`)
   - **What this is:** The research console links to the saved dossier once `END` arrives, manages an `EventSource`, and the archive loads reports via `/api/reports`.
   - **Problem:** `backend/api.py` never includes `dossier_id` in `ResearchResponse` or the SSE `END` payload; `research/page.tsx` stores `cleanupRef.current` but never calls it on unmount or reset (leaving streams running after navigating away); and `/api/reports` catches every backend error and returns `200 OK []` so the error banner never appears.
   - **Fix:** Include `dossier_id` in `api.py` responses, call `cleanupRef.current?.()` on unmount and `"New Query"`, and have `/api/reports` return `502`/`503` on backend failure.
   - **If we skip it:** Users cannot open permanent dossiers after live runs, leaving `/research` wastes backend LLM calls, and backend outages look like an empty archive.

7. **Module-level `asyncio.Semaphore` crashes across event loops; `execute_and_clean_searches` crashes on `None` fields** (`backend/models/model.py:L7`, `backend/agents/search_executor.py:L13, L147-L159, L207-L220`)
   - **What this is:** Global semaphores cap concurrent Gemini/Tavily calls, and `execute_and_clean_searches` normalizes search results into `SearchResult` objects.
   - **Problem:** Semaphores instantiated at import time bind to the first contended event loop and raise `RuntimeError: ... bound to a different event loop` in subsequent `asyncio.run()` calls or tests. In `search_executor.py`, if Tavily returns `{"results": None}` or `{"score": None}`, `score += 0.3` raises `TypeError` outside `try/except` and aborts the whole `asyncio.gather`.
   - **Fix:** Look up semaphores per running event loop (`WeakKeyDictionary`), and coerce `resp or {}`, `results or []`, and `float(item.get("score") or 0.5)` inside a defensive per-item block.
   - **If we skip it:** Multi-loop test/CLI runs crash on semaphore contention, and a single malformed Tavily item kills an entire research round.

8. **DuckDuckGo fallback breaks on real HTML and its snippets are wiped out by the 200-char quality filter** (`backend/agents/search_executor.py:L59-L69, L106-L123, L203`)
   - **What this is:** When Tavily fails or returns nothing, Anveshaka falls back to scraping DuckDuckGo Lite HTML.
   - **Problem:** DDG Lite returns short snippets (~80–180 chars) wrapped in `//duckduckgo.com/l/?uddg=...` redirects. The fallback drops `duckduckgo.com` URLs instead of unwrapping `uddg`, misaligns `zip(links, snippets)` when rows differ, and sends snippets into `_is_low_quality_content(min_length=200)`, which deletes almost every real DDG result.
   - **Fix:** Parse DDG Lite rows with `html.parser`, decode `uddg` targets, accept only `http`/`https` URLs, and pass a lower `min_length` for `duckduckgo` snippets.
   - **If we skip it:** The DuckDuckGo fallback silently returns zero usable results in production.

9. **Authority scoring is ignored when picking top 6 pages and can be spoofed by URL query strings** (`backend/agents/content_processor.py:L126-L127`, `backend/agents/search_executor.py:L50-L56`)
   - **What this is:** Search results get an authority score boost for trusted domains, then `content_processor` takes the top 6 per sub-question.
   - **Problem:** `content_processor.py:L127` slices `sq_results[:6]` without sorting by `score` first, and `_compute_authority_score` searches the whole URL string (`"arxiv.org" in lowered`), so `https://spam.site/?ref=arxiv.org` gets boosted.
   - **Fix:** Sort `sq_results` by `r.score` descending before `[:6]`, and check `urlparse(url).netloc` (not the path/query) in `_compute_authority_score`.
   - **If we skip it:** Low-quality pages outrank authoritative sources, and spam URLs with trusted domains in query params get boosted.

10. **Reflection agent hides source URLs, skips omitted sub-questions, and re-extracts duplicate URLs across rounds** (`backend/agents/reflection.py:L25, L48-L85`, `backend/agents/knowledge_store.py:L49-L55, L83-L95`, `backend/agents/content_processor.py:L121-L146`)
    - **What this is:** After each search round, `reflect()` checks whether each sub-question has `>= 3` claims from `>= 2` distinct sources, and Round 2 searches try to fill gaps.
    - **Problem:** `evidence_summary_for` omits `source_url` (showing only `source_title`), so distinct pages titled `"Documentation"` look like 1 source; `reflect()` does not ensure all `sub_questions` IDs appear in `verdicts` (so an omitted 0-evidence sub-question lets `all_sufficient` pass); and Round 2 re-extracts URLs already stored in Round 1, inflating claim counts.
    - **Fix:** Include unique source count and URLs in `_build_coverage_block`, normalize `verdicts` against all `store.sub_questions` IDs, and skip `(sub_question_id, source_url)` pairs already in `KnowledgeStore`.
    - **If we skip it:** Research loops stop prematurely with unanswered sub-questions or waste Round 2 extracting the same pages twice.

11. **Empty-evidence synthesis invites hallucination, `None` text blocks crash `report_synthesizer`, and error reports get saved as valid dossiers** (`backend/agents/report_synthesizer.py:L77-L120`, `backend/graph.py:L157-L175`)
    - **What this is:** `synthesize_report` turns `KnowledgeStore` evidence into the final Markdown report and `report_node` persists it to SQLite.
    - **Problem:** When `store.evidence` is empty, the LLM is still asked to write a cited report (encouraging invented facts/URLs). `_extract_text_content` crashes with `TypeError` on `{"text": None}` and leaks `str(dict)` for non-text blocks; when retries fail, it returns `"# Error generating report..."`, which `report_node` saves into the dossier archive as a normal report.
    - **Fix:** Return a deterministic "insufficient evidence" notice when `not store.evidence`, ignore non-text/`None` blocks in `_extract_text_content`, and raise on synthesis failure instead of saving an error banner to SQLite.
    - **If we skip it:** Users receive hallucinated reports when search fails or find error banners saved as permanent dossiers.

12. **`Dockerfile` editable install runs before `README.md`/`backend/` and ignores `uv.lock`** (`Dockerfile:L12-L18`, `pyproject.toml:L5`)
    - **What this is:** The container build installs Python dependencies into the image before copying backend code.
    - **Problem:** `pyproject.toml` sets `readme = "README.md"`, but `Dockerfile` only copies `pyproject.toml` before running `uv pip install --system -e .`, ignoring `uv.lock` and failing or producing unpinned builds.
    - **Fix:** Copy `pyproject.toml`, `uv.lock`, and `README.md` first, install locked dependencies (`uv sync --frozen --no-dev --no-install-project` or exported lock requirements), then copy `backend/`.
    - **If we skip it:** Cloud Run builds can fail on missing metadata or drift across builds.

---

## Should fix

13. **Duplicated 5-attempt LLM retry loops stack inside `ThrottledChat`'s `max_retries=10` (up to 55 attempts)** (`backend/models/model.py:L7-L23` and `backend/agents/*.py` 6 files)
    - **What this is:** Every one of the 6 LLM agents copies the same `for attempt in range(5): ... await asyncio.sleep(2 ** attempt)` loop around `ThrottledChat` (which also sets `max_retries=10`).
    - **Problem:** A single failing Gemini request can retry up to `5 * 11 = 55` times while holding one of the 10 `LLM_SEMAPHORE` slots across all inner retry waits, starving concurrent users until the 180s timeout fires.
    - **Fix:** Extract one shared `invoke_with_retry` helper (used by all 6 agents) and set `max_retries=1` or `2` on `ThrottledChat` so backoff waits happen outside `LLM_SEMAPHORE`. (Saves ~60 lines of duplicated retry boilerplate.)
    - **If we skip it:** Transient Gemini throttling can stall the entire API worker pool.

14. **Duplicated/drifted UI & pipeline code: `personal_run/my_use.py`, `BaseDossierStore`, `ThemeToggle.tsx`, and repeated title/date/SSE reset logic** (`personal_run/my_use.py:L1-L185`, `backend/storage.py:L16-L36`, `frontend/components/ThemeToggle.tsx:L1-L49`, `frontend/app/reports/page.tsx:L49-L55`, `frontend/app/report/[id]/page.tsx:L70-L77`)
    - **What this is:** Copies of the pipeline, unused abstractions, and duplicated formatting helpers across backend and frontend.
    - **Problem:** `personal_run/my_use.py` (185 lines) duplicates an outdated `graph.py` and crashes with `ModuleNotFoundError` because `sys.path` points to `..` instead of `../backend`. `BaseDossierStore` has only one implementation (`SQLiteDossierStore`). `ThemeToggle.tsx` (49 lines) is never imported anywhere. `formatTitle` is copy-pasted across archive and viewer pages.
    - **Fix:** Replace `personal_run/my_use.py` with a 15-line wrapper calling `backend/graph.py:run_research` (or delete), delete unused `ThemeToggle.tsx` and unused `KnowledgeStore` methods (`has_zero_evidence`, `coverage_summary`) if not needed, drop `BaseDossierStore` YAGNI interface, and extract one `formatReportTitle` helper.
    - **If we skip it:** Every change to the pipeline or title formatting has to be made in multiple places (and `my_use.py` stays broken).

15. **`ThemeProvider` returns `"dark"` even on light OS and triggers React hydration mismatch; undefined CSS tokens break badges/hovers** (`frontend/components/ThemeProvider.tsx:L18-L29, L83-L85`, `frontend/app/globals.css:L5-L29`)
    - **What this is:** Theme context resolves `"system"` preference and components style cards/badges with Tailwind tokens.
    - **Problem:** Line `L85` has `: "dark"` instead of `: "light"`, `ThemeProvider` reads `localStorage` during initial render (mismatching SSR), and `surface-secondary`, `amber`, and `amber-subtle` are missing from `globals.css` so hover backgrounds and `"Gap Flagged"` badges render transparent.
    - **Fix:** Fix line `L85` to `"light"`, gate `localStorage`/icon rendering with a `mounted` check, and define the 3 missing CSS tokens in `globals.css`.
    - **If we skip it:** Light-mode users see inverted toggle icons, hydration warnings in console, and invisible warning badges.

16. **Outline ToC anchor links never scroll; `"New Query"` leaves stale stage/stat state; stage/round counter desyncs** (`frontend/app/report/[id]/page.tsx:L45-L56, L265-L297`, `frontend/app/research/page.tsx:L73, L97-L130, L468-L481`, `backend/graph.py:L119, L165`, `backend/api.py:L145-L146`)
    - **What this is:** The report sidebar links to heading IDs, and the research console tracks stages and rounds.
    - **Problem:** `<ReactMarkdown>` adds no `id` attributes to headings (so ToC clicks do nothing); `generate_queries` and `execute_searches` both emit `stage: "Search"`, prematurely advancing the tracker; `reflect_node` increments `round_num` before stopping, persisting `rounds_executed` off by `+1` and showing `2 / 3` after 1 round; and `"New Query"` leaves old `stages`, `stats`, and `verdicts` visible.
    - **Fix:** Add heading `id` renderers to `ReactMarkdown`, distinguish `generate_queries` vs `execute_searches` completion, fix `round_num` tracking, and reset all research state in `"New Query"`.
    - **If we skip it:** Navigation in long reports is broken and live progress counters mislead users.

17. **Slow list endpoint loads every full Markdown report into memory and runs sync disk I/O on the event loop** (`backend/storage.py:L161-L181`, `backend/api.py:L268-L313, L343-L345`)
    - **What this is:** `GET /reports` lists up to 100 saved reports with byte sizes.
    - **Problem:** `list_dossiers` runs `SELECT *` (pulling full multi-kilobyte `report_markdown` blobs) solely to measure `len(...encode("utf-8"))`. `list_reports` and `get_report` also run synchronous `glob`, `stat`, and file reads on the asyncio event loop, and `api.py` uses `backend/reports` when `reports/` doesn't exist yet while `SQLiteDossierStore` always uses `ROOT_DIR/reports`.
    - **Fix:** Query `LENGTH(CAST(report_markdown AS BLOB))` without selecting the text column, unify `REPORTS_DIR`, and move disk fallback I/O into `asyncio.to_thread`.
    - **If we skip it:** Listing large archives wastes memory and stalls active SSE heartbeats.

18. **SSE stream lacks a total timeout, leaks internal backend URL/exceptions, and `port` defaults disagree (`8080` vs `8000`)** (`backend/api.py:L152-L249, L353`, `frontend/app/api/research/stream/route.ts:L1, L52-L55`)
    - **What this is:** `GET /research/stream` streams LangGraph progress through the Next.js proxy.
    - **Problem:** Unlike `POST /research` (180s timeout), the SSE stream has no timeout, leaves `task.cancel()` unawaited, and sends raw `str(e)` (and `${BACKEND}` URL from Next.js) to browsers. Also `api.py:L353` runs on `8080` while Next.js proxies, `test_stream.py`, and `README.md:L257` expect `8000`.
    - **Fix:** Apply `REQUEST_TIMEOUT` to `execute_graph()`, `await` cancelled tasks, sanitize client-facing errors, and standardize default local port vs Cloud Run `PORT`.
    - **If we skip it:** Hung streams tie up workers indefinitely and local dev fails without manual env setup.

19. **Critical untested paths and masked/broken tests across backend and frontend** (`backend/tests/test_api.py`, `backend/tests/test_utils.py:L21`, `frontend/package.json`)
    - **What this is:** Automated tests verifying the pipeline, API, and UI.
    - **Problem:** `query_synthesizer.py`, `subquestion_generator.py`, `reflection.py`, `models/model.py`, `graph.py` nodes, `lib/api.ts`, and all Next.js proxy routes have **0 tests**. `test_api.py` touches the real `reports/dossiers.db`; `test_utils.py:L21` has a tautological `or` assertion; `test_search_executor.py:L100` uses a 420-char mock that hides the DDG 200-char bug; and `frontend/package.json` has no `"test"` script while `npm run lint` fails with 2 ESLint errors (`Navbar.tsx:21`, `jest.config.js:1`).
    - **Fix:** Add `"test": "jest"` to `frontend/package.json`, fix the 2 ESLint errors, isolate `test_api.py` with `tmp_path`, fix `test_utils.py:L21`, and add unit tests for reflection verdict normalization, DDG fallback, `report_synthesizer` error/empty cases, and proxy routes.
    - **If we skip it:** Regressions in the core research loop and web proxies ship undetected.

---

## Nice to have

20. **Unused frontend dependencies, stale docs, and minor quality-filter/PDF polish** (`frontend/package.json:L21, L34, L36`, `frontend/components/ExportPdfButton.tsx:L81-L108`, `backend/agents/search_executor.py:L59-L84`, `backend/agents/content_processor.py:L54-L72`, `README.md:L103, L172, L187`)
    - **What this is:** Unused packages (`msw`, `ts-node`, `@playwright/test` with no `e2e/` directory), PDF export edge cases (`avoid-all` clipping, non-ASCII filename stripping, dark-mode CSS vars), strict `isalpha()` quality filter dropping numeric/tabular pages, unbounded per-source prompt length in `content_processor.py`, and stale README entries (`backend/app.py`, `web_client.py`).
    - **Fix:** Remove unused `msw`/`ts-node`/`playwright` (or wire them up), drop `"avoid-all"` and force light CSS vars in `ExportPdfButton`, count `isalnum()` in `_is_low_quality_content`, cap `sr.content` length, and remove missing file references in `README.md`.
    - **If we skip it:** Extra install weight, clipped PDFs, and missed quantitative search results.

*(Note: Smaller findings—such as `subquestion_generator` missing `priority` direction in prompt, `search_query_generator` lacking programmatic `exclude_queries` filtering, `query_synthesizer` embedding `{query}` in system prompt, `report_node` double-writing CLI `.md` files, `/health/ready` not checking `GEMINI_API_KEY`, `DOSSIER_DB_PATH` overriding `storage_dir`, `PipelineTracker` horizontal overflow, missing mobile nav, archive search ignoring `report.query`, `page.tsx` `"View All (3)"` count, and hardcoded LAN/WSL IPs in `next.config.ts`—are omitted from this top-20 ranked list and preserved losslessly in `project_audit/all_issues_found.md`.)*

---

**Verdict:** Fix the path traversal (`1`), SQLite connection leak/locking (`2`), wildcard CORS (`3`), and broken report/archive contracts (`4–6`) before exposing this app beyond localhost; then stabilize search/reflection/synthesis edge cases (`7–11`).
**Lean:** ~320 lines (`personal_run/my_use.py` 185L copy, 6x duplicated retry loops ~60L, unused `ThemeToggle.tsx` 49L, unused `BaseDossierStore` 20L, unused `KnowledgeStore` helpers 25L, duplicated title/cleanup code ~25L), -3 dev dependencies (`msw`, `ts-node`, `@playwright/test` if E2E is not implemented) possible.
**Not checked:** Live end-to-end execution against Gemini and Tavily APIs (no external API calls run), `frontend/playwright.config.ts` browser run (no `e2e/` specs exist), `pyright` / `ruff` (not installed locally), and production Cloud Run / Firebase App Hosting environment state.
