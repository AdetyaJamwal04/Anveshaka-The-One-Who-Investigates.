# Anveshaka — Master Audit Issues Ledger (`project_audit/all_issues_found.md`)

**Compiled from:** `project_audit/report.md` (Phase 2 Calibrated Audit) + `project_audit/final_findings.md` (Phase 3 `/ponytail-audit`)
**Graph Context:** `graphify-out/GRAPH_REPORT.md` (`605` nodes, `1128` edges, `39` communities)
**Status:** **HARD STOP — Pending Manual User Review & Scope/Priority Selection** (no source code modified)

---

## Summary by Category & Severity

| Category | IDs | High | Medium | Low | Total |
|---|---|---:|---:|---:|---:|
| Security & Trust Boundaries | `S-01` – `S-05` | 2 | 3 | 0 | 5 |
| Backend Core, Persistence & API | `B-01` – `B-15` | 4 | 9 | 2 | 15 |
| LangGraph Agents & Pipeline | `A-01` – `A-12` | 7 | 4 | 1 | 12 |
| Frontend, Proxies & UI | `F-01` – `F-20` | 9 | 8 | 3 | 20 |
| Deployment, Config & Tooling | `D-01` – `D-05` | 1 | 3 | 1 | 5 |
| Test Coverage & Test Quality | `T-01` – `T-04` | 0 | 4 | 0 | 4 |
| **Total** | | **23** | **31** | **7** | **61** |

---

## 1. Security & Trust Boundaries (`S-*`)

- **`S-01` [HIGH] Path Traversal in Report Retrieval, Storage & Next.js Proxy**
  - **Locations:** `backend/api.py:L318-L348`, `backend/storage.py:L105-L107, L113-L136, L186-L200`, `frontend/app/api/reports/[filename]/route.ts:L7-L11`
  - **Root Cause:** User-supplied `filename` / `dossier_id` is passed straight into `os.path.join(REPORTS_DIR, ...)` and `os.path.join(self.storage_dir, f"{clean_id}.md")` after only `.replace(".md", "")`, with no separator rejection (`/` / `\` / `..`) or `realpath` containment check.
  - **Impact:** Encoded traversal inputs (e.g., `..%5CREADME.md` or `..%2F..%2FREADME.md`) allow reading arbitrary `.md` files on the backend host (and arbitrary deletion via `delete_dossier`). `.replace(".md", "")` also strips `.md` anywhere in the string instead of `removesuffix(".md")`.

- **`S-02` [HIGH] Wildcard CORS + Unauthenticated Cost-Amplifying Endpoints**
  - **Locations:** `backend/api.py:L35-L45`
  - **Root Cause:** `CORSMiddleware` includes `"*"` in `allow_origins` alongside a hardcoded developer IP (`http://172.23.64.1:3000`) and exposes `POST /research` and `GET /research/stream` with no authentication or rate limiting.
  - **Impact:** Any third-party website can initiate expensive Gemini + Tavily research workflows from a visitor's browser.

- **`S-03` [MEDIUM] Unsafe URL Schemes & Incomplete URL Canonicalization**
  - **Locations:** `backend/agents/search_executor.py:L24-L27, L36-L47, L207-L220`, `backend/agents/report_synthesizer.py:L53-L74`
  - **Root Cause:** Neither `_canonicalize_url` nor `execute_and_clean_searches` validates `scheme in ("http", "https")` and non-empty `netloc`. `_canonicalize_url` returns early when `not parsed.query`, preserving `#fragments`, uppercase hosts/schemes, and trailing slashes.
  - **Impact:** Relative links (e.g., from DuckDuckGo Lite) or unsafe schemes (`javascript:`, `data:`, `file:`) can enter reports/dossiers; fragment and case differences break deduplication.

- **`S-04` [MEDIUM] Internal Backend URL & Raw Exception Leakage**
  - **Locations:** `backend/api.py:L138, L230`, `frontend/app/api/research/stream/route.ts:L33-L36, L52-L55`
  - **Root Cause:** `POST /research` (`detail=str(e)`) and `research_event_generator` (`{'error': str(e)}`) bypass `global_exception_handler` sanitization; `stream/route.ts` forwards raw backend error bodies and interpolates `${BACKEND}` + `err.message` into client SSE error events.
  - **Impact:** Internal service URLs, filesystem paths, and SDK details are exposed to browsers.

- **`S-05` [MEDIUM] Untrusted User Query Embedded Inside System Prompt**
  - **Locations:** `backend/agents/query_synthesizer.py:L14-L15, L73-L74`
  - **Root Cause:** `{query}` is interpolated into the `("system", ...)` message while `"user"` holds a static placeholder string.
  - **Impact:** Weakens system/user instruction separation against prompt injection.

---

## 2. Backend Core, Persistence & API (`B-*`)

- **`B-01` [HIGH] SQLite Connection Leak & Missing WAL/Busy Timeout**
  - **Locations:** `backend/storage.py:L56-L76, L78-L111, L113-L154, L156-L184, L186-L201`
  - **Root Cause:** Every DB method uses `with sqlite3.connect(self.db_path) as conn:` without calling `conn.close()` (`Connection.__exit__` commits/rolls back but does not close the connection), and neither `PRAGMA journal_mode=WAL` nor an increased `timeout` is set.
  - **Impact:** Leaks open file handles on every call and triggers `sqlite3.OperationalError: database is locked` under concurrent FastAPI `asyncio.to_thread` traffic.

- **`B-02` [HIGH] Module-Level `asyncio.Semaphore` Bound Across Event Loops**
  - **Locations:** `backend/models/model.py:L7`, `backend/agents/search_executor.py:L13`
  - **Root Cause:** `LLM_SEMAPHORE` and `TAVILY_SEMAPHORE` are created at module import time; in Python 3.13, semaphore contention binds `self._loop` to the active event loop.
  - **Impact:** Subsequent `asyncio.run(...)` calls or multi-loop test suites raise `RuntimeError: ... is bound to a different event loop`.

- **`B-03` [HIGH] `personal_run/my_use.py` Import Crash & Outdated Duplicate Pipeline**
  - **Locations:** `personal_run/my_use.py:L16-L27, L29-L185`
  - **Root Cause:** `sys.path` inserts repo root `..` instead of `../backend` before importing `schemas.schema`, `agents.*`, and `utils`; the file also carries a stale 185-line duplicate of `graph.py` (`MAX_ROUNDS = 3`, non-total `ResearchState`, no SQLite persistence).
  - **Impact:** Crashes immediately with `ModuleNotFoundError: No module named 'schemas'`; creates maintenance drift.

- **`B-04` [HIGH] `dossier_id` Never Emitted by `POST /research` or `GET /research/stream`**
  - **Locations:** `backend/api.py:L62-L65, L127-L130, L215-L225`, `backend/graph.py:L178-L181`
  - **Root Cause:** `report_node` returns `{"report_markdown": report, "dossier_id": dossier_id}`, but `api.py` omits `dossier_id` when constructing both `ResearchResponse` and the SSE `END` `final_payload`.
  - **Impact:** The frontend `"Permanent Dossier"` button never renders after a live run, and `POST /research` always returns `dossier_id=""`.

- **`B-05` [HIGH] `ReportSummary.modified` Format Mismatch (ISO-8601 vs Epoch Float)**
  - **Locations:** `backend/api.py:L292, L312`
  - **Root Cause:** `list_reports` returns `r.created_at` (ISO string) for SQLite dossiers and `str(stat.st_mtime)` (Unix seconds float string) for disk-only `.md` files.
  - **Impact:** Causes `frontend/app/reports/page.tsx` to display `"Jan 1, 1970"` for all SQLite-backed dossiers.

- **`B-06` [MEDIUM] `REPORTS_DIR` vs `SQLiteDossierStore.storage_dir` Directory Split-Brain**
  - **Locations:** `backend/api.py:L268-L273`, `backend/storage.py:L44-L53`, `Dockerfile:L18-L20`
  - **Root Cause:** `api.py` falls back to `backend/reports` if `ROOT_DIR/reports` does not exist at import time, whereas `SQLiteDossierStore` always defaults to `ROOT_DIR/reports` and creates it later.
  - **Impact:** In clean containers (where `reports/` is excluded by `.gcloudignore`), `api.py` and `storage.py` point at different directories, breaking `ReportSummary.path` and disk backfill.

- **`B-07` [MEDIUM] `DOSSIER_DB_PATH` Env Var Overrides Explicit `storage_dir` & Lacks `makedirs`**
  - **Locations:** `backend/storage.py:L51-L54`
  - **Root Cause:** `os.getenv("DOSSIER_DB_PATH", ...)` takes precedence even when a caller explicitly passes `storage_dir` (e.g., tests), and parent directories of `DOSSIER_DB_PATH` are never created.
  - **Impact:** Tests/callers passing `storage_dir` silently write to the env DB path; nested custom DB paths fail on `_init_db()`.

- **`B-08` [MEDIUM] SSE Stream Lacks Timeout, Exits `astream` Early, & Leaves Cancelled Task Unawaited**
  - **Locations:** `backend/api.py:L152-L249`
  - **Root Cause:** `GET /research/stream` lacks the `180.0s` `REQUEST_TIMEOUT` enforced on `POST /research`; `execute_graph` calls `return` inside `async for` over `astream`; `finally` calls `task.cancel()` without `await`ing it and always runs `await asyncio.sleep(0.5)`.
  - **Impact:** Hung streams tie up workers indefinitely, `astream` is left unclosed, and client disconnects risk unretrieved task exceptions or unnecessary sleep latency.

- **`B-09` [MEDIUM] Retry Amplification (`5 * 11 = 55`) & Semaphore Starvation in `ThrottledChat`**
  - **Locations:** `backend/models/model.py:L7, L13-L23` + 6 agent files
  - **Root Cause:** `ThrottledChat` configures `max_retries=10, timeout=120` while holding `LLM_SEMAPHORE` inside `_agenerate`, and every agent wraps `ainvoke` in a 5-attempt outer retry loop catching bare `Exception`. `_astream` is also not overridden.
  - **Impact:** Failing calls can issue up to 55 attempts and hold semaphore slots across backoff waits, starving concurrent requests.

- **`B-10` [MEDIUM] `report_node` Emits `dossier_id` on Save Failure & `run_research()` Double-Writes `.md`**
  - **Locations:** `backend/graph.py:L170-L181, L226-L238`
  - **Root Cause:** `report_node` catches persistence exceptions and still returns `dossier_id`; `run_research()` writes a second timestamped `.md` file directly to `reports/` after `report_node` already persisted one via `SQLiteDossierStore`.
  - **Impact:** Failed persistence returns dangling `dossier_id`s (`404`); CLI runs create duplicate `.md` files (one unindexed).

- **`B-11` [MEDIUM] `/health/ready` Hardcodes `"llm": "configured"` Without Key Check**
  - **Locations:** `backend/api.py:L98-L107`, `backend/config.py:L11-L12`
  - **Root Cause:** `readiness()` checks storage only and hardcodes `"llm": "configured"` without verifying `GEMINI_API_KEY` or `TAVILY_API_KEY`.
  - **Impact:** Containers missing API keys report ready (`200 OK`) and fail all research requests.

- **`B-12` [MEDIUM] Full-Markdown Blob Load on `list_dossiers`, Missing NULL Guards, & Blocking Sync Disk I/O**
  - **Locations:** `backend/storage.py:L58-L74, L145-L152, L161-L181`, `backend/api.py:L284-L313, L343-L345`
  - **Root Cause:** `list_dossiers` runs `SELECT *` (loading full `report_markdown` for up to 100 rows) only to compute byte length in `api.py:L291`; nullable SQL integer columns lack `or 0` guards; `list_reports` / `get_report` run synchronous `glob.glob`, `os.stat`, and `open().read()` on the asyncio event loop (and expose server absolute paths in `ReportSummary.path`).
  - **Impact:** Wastes memory/DB I/O, stalls SSE heartbeats during disk reads, and can fail Pydantic validation on NULL DB fields.

- **`B-13` [MEDIUM] `rounds_executed` Off-by-One & Unvalidated Runtime `MAX_ROUNDS`**
  - **Locations:** `backend/graph.py:L37, L119, L127-L129, L165`
  - **Root Cause:** `reflect_node` increments `round_num` *before* `should_continue` evaluates exit; `report_node` persists `state.get("round_num", 1)`. `should_continue` also re-reads `int(os.getenv("MAX_ROUNDS", "2"))` without a `ValueError` guard.
  - **Impact:** 1-round runs persist `rounds_executed = 2` (and emit `round_num = 2` to SSE); 2-round runs persist `3`; invalid `MAX_ROUNDS` env var crashes routing.

- **`B-14` [LOW] Lean / YAGNI: Single-Implementation `BaseDossierStore` & Unused `KnowledgeStore` Methods**
  - **Locations:** `backend/storage.py:L16-L36`, `backend/agents/knowledge_store.py:L30-L32, L59-L81`
  - **Root Cause:** `BaseDossierStore` ABC has only one concrete class (`SQLiteDossierStore`); `has_zero_evidence()` and `coverage_summary()` are never called outside unit tests (and perform repeated `O(S * E)` scans).
  - **Impact:** Unnecessary abstraction and dead maintenance surface (~45 lines).

- **`B-15` [LOW] `slugify_topic` Edge Cases, `main.py` Arg Truncation, & `schema.py` Hygiene**
  - **Locations:** `backend/utils.py:L23-L39`, `backend/main.py:L23`, `backend/schemas/schema.py:L2, L34, L60`
  - **Root Cause:** Punctuation-only `entities` (e.g., `["???"]`) causes `slugify_topic` to return `"research_report"` instead of falling back to `query`; `main.py` uses `sys.argv[1]` dropping unquoted multi-word queries; `schema.py` has unused `List`, stale `# e.g. "sq_1_q1"` comment, and mutable `= []` default on `SubQuestionVerdict.suggested_angles`.
  - **Impact:** Minor filename/CLI quirks and schema lint/consistency drift.

---

## 3. LangGraph Agents & Research Pipeline (`A-*`)

- **`A-01` [HIGH] Unhandled `None` Values Crash `execute_and_clean_searches`**
  - **Locations:** `backend/agents/search_executor.py:L147-L148, L158-L159, L207-L220`, `backend/schemas/schema.py:L41-L48`
  - **Root Cause:** `resp.get("results", [])` returns `None` when key exists with `None`; `item.get("score", 0.5)` returns `None` when `"score": None`, crashing `score += 0.3` with `TypeError`; `L200-L220` runs outside `try/except`.
  - **Impact:** One malformed Tavily result crashes `asyncio.gather(*tasks)` and aborts the search round.

- **`A-02` [HIGH] DuckDuckGo Fallback Fails on Real DDG Lite HTML & 200-Char Quality Filter**
  - **Locations:** `backend/agents/search_executor.py:L59-L69, L106-L123, L203`
  - **Root Cause:** DDG Lite snippets are ~80–180 chars and get wiped out by `_is_low_quality_content(content, min_length=200)`; `link_pattern` assumes fixed attribute order; `zip(links, snippets)` misaligns missing snippets; `if "duckduckgo.com" in url: continue` drops `//duckduckgo.com/l/?uddg=...` redirects instead of unwrapping `uddg`, while relative `/l/?uddg=...` slips through.
  - **Impact:** DuckDuckGo fallback yields zero usable results on real searches.

- **`A-03` [HIGH] Authority Score Ignored by `content_processor` & Spoofable via URL Path/Query**
  - **Locations:** `backend/agents/content_processor.py:L126-L127`, `backend/agents/search_executor.py:L50-L56`
  - **Root Cause:** `content_processor` slices `sq_results[:6]` without sorting by `sr.score` descending; `_compute_authority_score` searches `auth in lowered` across the entire URL instead of `urlparse(url).netloc`.
  - **Impact:** Authority ranking has no effect on LLM inputs, and spam URLs like `https://spam.com/?ref=arxiv.org` receive `+0.3`.

- **`A-04` [HIGH] `reflection.py` Requires `>= 2` Distinct Sources While Hiding URLs & Source Counts**
  - **Locations:** `backend/agents/reflection.py:L25, L30, L48-L66`, `backend/agents/knowledge_store.py:L83-L95`
  - **Root Cause:** `_build_coverage_block` calls `store.evidence_summary_for(sq.id)`, which omits `source_url` and unique source count (`KnowledgeStore.coverage_summary()` computes it but is unused).
  - **Impact:** Distinct URLs with generic titles (e.g., `"Documentation"`) look like 1 source (causing unnecessary Round 2 runs), while 1 URL with differing titles looks like multiple sources.

- **`A-05` [HIGH] Unvalidated Reflection Verdicts Bypass Coverage or Waste Round 2+**
  - **Locations:** `backend/agents/reflection.py:L69-L85`, `backend/graph.py:L80-L90, L131-L135`
  - **Root Cause:** `reflect()` returns `result.verdicts` without ensuring every `sq.id` in `store.sub_questions` is represented or filtering hallucinated IDs.
  - **Impact:** Omitted 0-evidence sub-questions let `all_sufficient` pass to `report`; hallucinated `sq_99` with `"needs_more"` causes `weak_sqs == []` and wastes LLM calls until `MAX_ROUNDS`.

- **`A-06` [HIGH] Cross-Round URL & Evidence Duplication Inflates `KnowledgeStore`**
  - **Locations:** `backend/agents/content_processor.py:L48-L51, L121-L146`, `backend/agents/knowledge_store.py:L49-L55`
  - **Root Cause:** `_dedupe_by_url` only deduplicates within the current round's batch, and `KnowledgeStore.add_evidence()` unconditionally extends `self.evidence`.
  - **Impact:** Round 2 re-extracts Round 1 URLs, inflating `evidence_count()` and bloating synthesis prompts with duplicate claims.

- **`A-07` [HIGH] `report_synthesizer.py` Empty-Evidence Hallucination, `None` Text Block Crash, Unvalidated Citations & Error Persistence**
  - **Locations:** `backend/agents/report_synthesizer.py:L48-L120`, `backend/graph.py:L157-L175`
  - **Root Cause:** Empty `store.evidence` still prompts the LLM for a full cited report; `_extract_text_content` converts non-text dicts via `str(p)` and crashes with `TypeError` on `{"text": None}`; inline `[N]` citations and References are unvalidated; retry exhaustion returns `"# Error generating report..."` which `report_node` saves to SQLite as a valid dossier.
  - **Impact:** Hallucinated reports when search fails, preventable crashes on thinking/null content blocks, and error banners archived as research dossiers.

- **`A-08` [MEDIUM] Duplicated 5-Attempt LLM Retry Loops Across All 6 Agents**
  - **Locations:** `backend/agents/query_synthesizer.py:L69-L83`, `subquestion_generator.py:L95-L110`, `search_query_generator.py:L95-L110`, `content_processor.py:L86-L100`, `reflection.py:L77-L89`, `report_synthesizer.py:L106-L119`
  - **Root Cause:** All 6 agents copy-paste the same `for attempt in range(5): ... asyncio.sleep(2 ** attempt)` loop catching bare `Exception` (including non-retryable 400/401/403 errors).
  - **Impact:** ~60 lines of duplicated error-handling code and wasted retries on permanent failures.

- **`A-09` [MEDIUM] `search_query_generator.py` Lacks Programmatic Dedup, Wastes Call on `[]`, & Repeats `sq.text`**
  - **Locations:** `backend/agents/search_query_generator.py:L79-L93, L114-L136, L138-L177`
  - **Root Cause:** `exclude_queries` is prompt-only; `_coverage_check_and_fill` falls back to `sq.text` even if already in `exclude_queries`; `generate_search_queries([])` invokes the LLM with empty input; empty `suggested_angles` renders `"  (none)"`.
  - **Impact:** Duplicate searches across rounds and wasted LLM calls on empty sub-question lists.

- **`A-10` [MEDIUM] `subquestion_generator.py` Undefined `priority` Scale & Unbounded Output; `query_synthesizer.py` Fatal Failure**
  - **Locations:** `backend/agents/subquestion_generator.py:L7-L9, L20-L78, L132-L142`, `backend/agents/query_synthesizer.py:L69-L85`, `backend/graph.py:L54-L55`
  - **Root Cause:** Prompt never specifies whether `priority=1` is highest or lowest before sorting ascending; empty/duplicate/excess sub-questions aren't filtered/capped; `synthesize_query` returning `None` raises `ValueError` in `graph.py` with no fallback (`result.original_query` is also not pinned to `query`).
  - **Impact:** Inverted sub-question prioritization, unbounded fan-out, and hard pipeline aborts on `query_synthesizer` failure.

- **`A-11` [MEDIUM] Tavily Import-Order/Client Lifecycle, Identical Retry, & Strict `isalpha()` Filter**
  - **Locations:** `backend/agents/search_executor.py:L11, L59-L84, L136, L151-L157`, `backend/config.py:L8-L11`
  - **Root Cause:** Module-level `AsyncTavilyClient()` relies on `config.py`'s `load_dotenv()` having already run and leaks/binds its `httpx.AsyncClient`; `search_depth="basic"` retries with identical parameters; `_is_low_quality_content(min_alpha_ratio=0.6)` uses `c.isalpha() / len(content)`.
  - **Impact:** Standalone imports miss `.env` keys; quantitative benchmarks, tables, and code docs get falsely dropped as low quality; basic retries waste Tavily quota.

- **`A-12` [LOW] Unbounded Source Prompt Size, Unsanitized Claims, & Prompt/State Consistency Drift**
  - **Locations:** `backend/agents/content_processor.py:L54-L72, L131-L146`, `backend/agents/query_synthesizer.py:L24-L47`, `backend/agents/search_query_generator.py:L27-L39`, `backend/agents/search_executor.py:L186-L223`, `backend/agents/knowledge_store.py:L49-L55`
  - **Root Cause:** `_build_sources_block` injects unbounded `sr.content`; blank/duplicate claims aren't filtered; `query_synthesizer` intent examples omit `evaluation`/`trend_analysis`/`causal`; `search_query_generator` says `"exactly 2"` vs `"at least 2"`; `search_executor` mutates `sq.status` in place; `KnowledgeStore` accepts orphan `sub_question_id`s counted in `graph.py:L163-L164`.
  - **Impact:** Potential token spikes on huge pages, inconsistent prompt instructions, and count discrepancies if state is copied.

---

## 4. Frontend, Proxies & UI (`F-*`)

- **`F-01` [HIGH] Markdown Reports Render Unstyled + Missing Print Banner / `@media print` CSS**
  - **Locations:** `frontend/app/globals.css:L104-L182`, `frontend/app/research/page.tsx:L488-L507`, `frontend/app/report/[id]/page.tsx:L248-L269`
  - **Root Cause:** Containers use `className="report-content"` and print banners use `print-dossier-banner` / `banner-top` / `banner-meta`, none of which exist in `globals.css`, while `.prose-ledger` (`L104-L182`) is unused (and lacks `ol`, `hr`, `h4-h6`).
  - **Impact:** Tailwind v4 Preflight strips all report typography, list bullets, and table borders, and browser print views render unstyled banners.

- **`F-02` [HIGH] Archive `"MD"` Download Link Saves JSON Wrapper Instead of Markdown**
  - **Locations:** `frontend/app/reports/page.tsx:L240-L248`, `frontend/app/api/reports/[filename]/route.ts:L3-L20`
  - **Root Cause:** `<a href="/api/reports/..." download={report.filename}>MD</a>` hits a route returning JSON (`{ filename, content, ... }`) rather than `text/markdown`.
  - **Impact:** Downloaded `.md` files contain raw JSON instead of Markdown.

- **`F-03` [HIGH] All SQLite-Backed Dossiers Display `"Jan 1, 1970"` in `/reports`**
  - **Locations:** `frontend/app/reports/page.tsx:L57-L71` (coupled with `B-05`)
  - **Root Cause:** `formatDate` unconditionally runs `parseFloat(timestampStr) * 1000`, which parses `"2026-12-05T..."` as `2026` seconds (`Jan 1, 1970`).
  - **Impact:** Every SQLite dossier displays `"Jan 1, 1970"` in the archive UI.

- **`F-04` [HIGH] Stale `dossierId` Not Reset Between Research Runs**
  - **Locations:** `frontend/app/research/page.tsx:L117-L121, L209-L228, L456-L481` (coupled with `B-04`)
  - **Root Cause:** Neither `startResearch` nor `"New Query"` calls `setDossierId(null)`.
  - **Impact:** Once populated, subsequent research runs retain the prior run's `dossierId`.

- **`F-05` [HIGH] SSE `EventSource` Never Cleaned Up on Unmount or Reset**
  - **Locations:** `frontend/app/research/page.tsx:L83, L231-L245, L468-L481`
  - **Root Cause:** `cleanupRef.current` is assigned but never invoked on component unmount, `"New Query"`, or before starting a new query.
  - **Impact:** Leaks open `EventSource` connections, runs state updates after unmount, and keeps backend LangGraph execution alive.

- **`F-06` [HIGH] `/api/reports` Proxy Swallows Backend Failures as `200 OK []`**
  - **Locations:** `frontend/app/api/reports/route.ts:L3-L11`, `frontend/app/reports/page.tsx:L143-L165`, `frontend/app/page.tsx:L25-L35`
  - **Root Cause:** `route.ts` ignores `!res.ok` and catches all errors returning `Response.json([], { status: 200 })`.
  - **Impact:** Backend outages masquerade as `"Archive is currently empty"` (unreachable error UI), and non-array error JSON causes `.slice`/`.filter` UI crashes.

- **`F-07` [HIGH] Outline ToC Anchor Links Never Scroll (Missing Heading `id`s)**
  - **Locations:** `frontend/app/report/[id]/page.tsx:L45-L56, L265-L297`
  - **Root Cause:** `<ReactMarkdown>` is configured without `rehype-slug` or custom heading renderers adding `id` attributes; regex also matches `#` comments inside fenced code blocks and preserves markdown formatting in heading text.
  - **Impact:** Clicking items in the report Outline sidebar never scrolls to the section.

- **`F-08` [HIGH] Undefined Tailwind v4 Theme Tokens (`surface-secondary`, `amber`, `amber-subtle`)**
  - **Locations:** `frontend/app/globals.css:L5-L29`, `ResearchFacets.tsx:L37, L61, L88`, `LiveActivity.tsx:L62, L90`, `reports/page.tsx:L108, L150, L209-L221`, `report/[id]/page.tsx:L154, L220-L240, L288`, `ExportPdfButton.tsx:L21`, `ThemeToggle.tsx:L40`
  - **Root Cause:** Components reference custom color utilities that are absent from `@theme` and `:root`/`.dark` in `globals.css`.
  - **Impact:** Card headers, hover states, and `"Gap Flagged"` (`needs_more`) badges render transparent/unstyled.

- **`F-09` [HIGH] `ThemeProvider` `resolvedTheme` Bug & React Hydration Mismatch**
  - **Locations:** `frontend/components/ThemeProvider.tsx:L18-L29, L83-L85`, `frontend/components/Navbar.tsx:L64-L74`
  - **Root Cause:** `ThemeProvider.tsx:L85` returns `"dark"` in both ternary branches (`? "dark" : "dark"`), and initializes state synchronously from `localStorage` while `Navbar.tsx:L69` branches JSX on `resolvedTheme` without a `mounted` gate.
  - **Impact:** Light-mode OS users under `"system"` theme get `resolvedTheme === "dark"`; saved `"light"` preference triggers a React hydration mismatch.

- **`F-10` [MEDIUM] Pipeline Stage & Round Desync (`Search` Collision, Multi-Round Reset, `MAX_ROUNDS` 3 vs 2)**
  - **Locations:** `backend/api.py:L142-L150`, `frontend/app/research/page.tsx:L73, L97-L130, L166-L168, L220`
  - **Root Cause:** `generate_queries` and `execute_searches` both emit `stage: "Search"`, prematurely advancing `"Extract"` to active; Round 2+ never resets `"Extract"`/`"Reflect"`/`"Report"` to `"pending"`; UI hardcodes `maxRounds: 3` while backend defaults to `2` (and `reflect_node` emits `round_num + 1`).
  - **Impact:** Live stage tracker and round counter (`2 / 3` after 1 round) mislead users.

- **`F-11` [MEDIUM] `"New Query"` Reset Leaves Stale Stages, Verdicts, Stats, & Error**
  - **Locations:** `frontend/app/research/page.tsx:L468-L481`
  - **Root Cause:** Reset handler only clears `report`, `activityLog`, `subQuestions`, and `query`.
  - **Impact:** Telemetry ribbon (`stats.queryCount > 0`), completed pipeline stages, verdicts, and error banners persist across resets.

- **`F-12` [MEDIUM] Query Length Validation Mismatch (`< 5` or `> 1000` Chars)**
  - **Locations:** `frontend/app/page.tsx:L37-L44`, `frontend/app/research/page.tsx:L202-L203, L321-L334`, `backend/api.py:L251`, `frontend/app/api/research/stream/route.ts:L22-L24`
  - **Root Cause:** UI only checks `query.trim().length > 0` without enforcing the backend's `5..1000` bounds.
  - **Impact:** Short/overlong queries pass form submission only to fail immediately on the server.

- **`F-13` [MEDIUM] Responsive & Accessibility Gaps (`PipelineTracker` Overflow, Mobile Nav, Duplicate `<h1>`)**
  - **Locations:** `frontend/components/PipelineTracker.tsx:L12-L74`, `frontend/components/Navbar.tsx:L20, L30-L60`
  - **Root Cause:** `PipelineTracker` requires `> 700px` width without `overflow-x-auto` or wrapping; `Navbar` hides nav links under `md:flex` with no mobile menu, renders an `<h1>` wordmark alongside page `<h1>`s, and displays a static `"Provenance"` `<span>` (`pathname.startsWith("/report")` also triggers both `/reports` and `/report/[id]`).
  - **Impact:** Mobile horizontal clipping, missing mobile navigation, and broken heading hierarchy.

- **`F-14` [MEDIUM] Proxy Routes Missing `res.ok` / Error Fidelity, `no-store`, & Timeouts**
  - **Locations:** `frontend/app/api/health/route.ts:L3-L11`, `frontend/app/api/reports/route.ts:L3-L11`, `frontend/app/api/reports/[filename]/route.ts:L8-L19`
  - **Root Cause:** `health/route.ts` ignores `!res.ok`; `reports/[filename]/route.ts` turns all non-OK responses (`500`, `502`, `422`) into `404`; none pass `cache: "no-store"` or `AbortSignal.timeout`.
  - **Impact:** Masked server errors, stale cached responses, and hung proxy requests.

- **`F-15` [MEDIUM] `ExportPdfButton` Pagination, Non-ASCII Filename, Dark-Mode Leakage, & `alert()`**
  - **Locations:** `frontend/components/ExportPdfButton.tsx:L35-L39, L81-L111, L135-L219`
  - **Root Cause:** `pagebreak: { mode: ["avoid-all", ...] }` prevents breaking inside tall elements; `sanitizedTitle` strips non-ASCII characters (`Anveshaka_.pdf`); `applyPrintStyles` doesn't override `.dark` CSS custom properties or style `em`/`del`/`sub`/`sup`/`img`/checkboxes; failures call blocking `window.alert()`.
  - **Impact:** Clipped PDFs, blank filenames for non-Latin titles, dark-mode text contrast risk, and jarring modal alerts.

- **`F-16` [MEDIUM] Archive Search Ignores `report.query`, Stale-Fetch Races, & Double `decodeURIComponent`**
  - **Locations:** `frontend/app/reports/page.tsx:L73-L80`, `frontend/app/page.tsx:L25-L35`, `frontend/app/report/[id]/page.tsx:L22, L30-L42`
  - **Root Cause:** `filteredReports` only searches `filename`, not `report.query`; `app/page.tsx` and `report/[id]/page.tsx` lack `useEffect` unmount/cancellation guards; `report/[id]/page.tsx:L33` calls `decodeURIComponent` on an already-decoded `useParams().id`.
  - **Impact:** Searching visible query text returns no results; rapid route switches risk stale state overwrites; `%` in IDs throws `URIError`.

- **`F-17` [MEDIUM] ESLint Errors Blocking `npm run lint`**
  - **Locations:** `frontend/components/Navbar.tsx:L10, L21`, `frontend/jest.config.js:L1`, `frontend/app/research/page.tsx:L27`, `frontend/components/PipelineTracker.tsx:L17`
  - **Root Cause:** Unescaped `//` comment textnode in JSX (`Navbar.tsx:21`), `require()` import in `jest.config.js:1`, and 3 unused imports/variables (`Sparkles`, `theme`, `isPending`).
  - **Impact:** `npm run lint` fails with exit code 1 (`2` errors, `3` warnings).

- **`F-18` [LOW] SSE Truthiness Checks, Empty-Report `END` Edge Case, & Silent Parse Failures**
  - **Locations:** `frontend/app/research/page.tsx:L117, L139, L147, L166, L189`, `frontend/lib/api.ts:L56-L63`
  - **Root Cause:** `if (event.query_count)` / `result_count` / `round_num` / `report` use truthiness instead of `!== undefined` (or handling empty `report` on `END` as an error); malformed SSE JSON in `api.ts` is only logged to `console.error`.
  - **Impact:** Zero counts log generic messages and empty `END` reports stall without error UI.

- **`F-19` [LOW] Landing `"View All (3)"` Misleading Count & Unused Backend Metadata**
  - **Locations:** `frontend/app/page.tsx:L29, L275`, `frontend/lib/types.ts:L95, L104-L109`
  - **Root Cause:** Displays `recentReports.length` (capped at 3 via `.slice(0, 3)`) as the total count; `ReportSummary.intent` and `ReportDetail` fields (`query`, `created_at`, `read_time_minutes`, `sources_count`, `claims_count`) are ignored in favor of filename/regex guesses.
  - **Impact:** Misleading archive badge and unused API metadata.

- **`F-20` [LOW] Lean / Dead & Duplicated Frontend Code**
  - **Locations:** `frontend/components/ThemeToggle.tsx:L1-L49`, `frontend/package.json:L34, L36`, `frontend/app/reports/page.tsx:L49-L55`, `frontend/app/report/[id]/page.tsx:L70-L77`, `frontend/app/research/page.tsx:L488-L507`
  - **Root Cause:** `ThemeToggle.tsx` is never imported; `msw` and `ts-node` devDeps are unused; `formatTitle` and report-print-banner/markdown JSX are duplicated across pages.
  - **Impact:** Dead code and duplicate UI logic (~80+ lines, 2 unused packages).

---

## 5. Deployment, Config & Tooling (`D-*`)

- **`D-01` [HIGH] `Dockerfile` Editable Install Before `README.md` / `backend/` & Ignores `uv.lock`**
  - **Locations:** `Dockerfile:L12-L18`, `pyproject.toml:L5`
  - **Root Cause:** Runs `uv pip install --system -e .` with only `pyproject.toml` copied (missing `README.md` referenced in `pyproject.toml:5` and ignoring `uv.lock`).
  - **Impact:** Container builds risk metadata failure on `README.md` and non-reproducible dependency versions.

- **`D-02` [MEDIUM] Default Port Mismatch (`8080` vs `8000`) Across Backend, Proxies, & Docs**
  - **Locations:** `backend/api.py:L353`, `Dockerfile:L23, L26`, `backend/test_stream.py:L5`, `frontend/app/api/**/route.ts:L1`, `README.md:L87, L121, L257`
  - **Root Cause:** `api.py:__main__` and `Dockerfile` bind `8080`, while Next.js proxies, `test_stream.py`, and `README.md:257` (`gcloud run deploy --port 8000`) use `8000`.
  - **Impact:** Local dev and Cloud Run deployment instructions break unless `PORT`/`BACKEND_URL` are manually overridden.

- **`D-03` [MEDIUM] Firebase App Hosting & Cloud Run Configuration Gaps**
  - **Locations:** `frontend/apphosting.yaml:L3-L31`, `frontend/firebase.json:L4`, `frontend/app/api/research/stream/route.ts:L4`, `Dockerfile:L1-L26`
  - **Root Cause:** `export const maxDuration = 300;` is Vercel-only (ignored on Cloud Run); `BACKEND_URL` has `BUILD` availability despite runtime-only use; `Dockerfile` runs as `root` with no `HEALTHCHECK` or `--proxy-headers`; SQLite + `reports/*.md` is ephemeral per Cloud Run instance.
  - **Impact:** SSE requests may hit default Cloud Run timeouts; containers run as root; dossiers are lost across Cloud Run scaling/restarts.

- **`D-04` [MEDIUM] Missing Frontend Test Scripts, Missing `e2e/`, & Hardcoded Dev IPs**
  - **Locations:** `frontend/package.json:L5-L10, L21`, `frontend/playwright.config.ts:L4`, `frontend/next.config.ts:L4`
  - **Root Cause:** `package.json` lacks `"test"`, `"typecheck"`, and `"test:e2e"` scripts (`npm test` fails); `playwright.config.ts` points to non-existent `./e2e`; `next.config.ts` hardcodes local LAN/WSL IPs in `allowedDevOrigins`.
  - **Impact:** CI/local `npm test` fails and Playwright config is broken/unused.

- **`D-05` [LOW] Undeclared Python Dev Deps, Pytest Collection Hazard, `pyrightconfig.json`, & Stale `README.md`**
  - **Locations:** `pyproject.toml:L11-L25`, `backend/test_direct.py`, `backend/test_stream.py`, `pyrightconfig.json:L1-L8`, `README.md:L103, L172, L187`
  - **Root Cause:** `anyio` and `httpx` are used in `backend/tests/` without declaration in `pyproject.toml`; `backend/test_stream.py` defines `def test_stream()` with no assertions; `pyrightconfig.json` lacks `include`/`exclude`/`typeCheckingMode`; `README.md` references non-existent `backend/app.py` and `backend/models/web_client.py` (with stale `.pyc` in `__pycache__`).
  - **Impact:** Reproducibility/tooling friction and misleading documentation.

---

## 6. Test Coverage & Test Quality (`T-*`)

- **`T-01` [MEDIUM] `test_api.py` Mutates/Reads Live Workspace `reports/dossiers.db`**
  - **Locations:** `backend/tests/test_api.py:L1-L31`
  - **Root Cause:** `test_api.py` calls `get_dossier_store()` without overriding or mocking `storage_dir` to `tmp_path`.
  - **Impact:** Running tests reads/initializes the live workspace `reports/dossiers.db` instead of running isolated.

- **`T-02` [MEDIUM] Tautological & Bug-Masking Existing Unit Tests**
  - **Locations:** `backend/tests/test_utils.py:L21`, `backend/tests/test_search_executor.py:L100`
  - **Root Cause:** `test_utils.py:L21` asserts `assert "impact" not in slug or "mephentermine" in slug` (passes even though `"impact"` is in `slug`); `test_search_executor.py:L100` mocks a 420-char DDG snippet, masking the 200-char rejection bug (`A-02`).
  - **Impact:** False confidence in broken behavior.

- **`T-03` [MEDIUM] Major Backend Untested Modules & Endpoints**
  - **Locations:** `backend/tests/`
  - **Root Cause:** Zero tests exist for `query_synthesizer.py`, `subquestion_generator.py`, `reflection.py`, `models/model.py`, all 7 nodes in `graph.py`, `POST /research`, `GET /research/stream`, `GET /reports/{filename}`, `/health/ready` `503`, and path traversal rejection.
  - **Impact:** Core orchestration, streaming, reflection, and security guards lack regression coverage.

- **`T-04` [MEDIUM] Near-Zero Frontend Test Coverage**
  - **Locations:** `frontend/`
  - **Root Cause:** Only 1 20-line smoke test (`PipelineTracker.test.tsx`) exists; zero tests cover `lib/api.ts`, all 4 API proxy routes, all 4 pages, `ExportPdfButton`, `ResearchFacets`, `LiveActivity`, `Navbar`, and `ThemeProvider`.
  - **Impact:** Cross-layer contract and UI regressions go undetected.
