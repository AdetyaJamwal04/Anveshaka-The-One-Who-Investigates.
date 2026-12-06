# Anveshaka Backend, Security, Agents & Tooling Remediation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (with superpowers:test-driven-development and ponytail `full` mode) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Do **not** run `git commit` unless explicitly requested.

**Goal:** Remediate every non-frontend, non-deployment issue in `project_audit/all_issues_found.md` (`S-01`–`S-05`, `B-01`–`B-15`, `A-01`–`A-12`, `T-01`–`T-03`, and Python/repo tooling items in `D-02`/`D-05`) via minimal, root-cause fixes backed by RED→GREEN TDD.

**Architecture:** Fix cross-cutting infrastructure first (loop-scoped async semaphores, shared LLM retry helper, SQLite connection/WAL/path-containment hardening), then secure and align FastAPI REST/SSE contracts (`dossier_id`, ISO dates, timeouts, CORS, error sanitization), then harden every LangGraph agent stage (`search_executor`, query/subquestion generators, `content_processor`, `knowledge_store`, `reflection`, `report_synthesizer`, `graph`), and finally clean repo scripts/tooling without touching `frontend/`, `Dockerfile`, `apphosting.yaml`, or `firebase.json`.

**Tech Stack:** Python 3.13+, FastAPI, Pydantic v2, LangGraph, LangChain Google GenAI, Tavily, SQLite (`sqlite3`), pytest, anyio, httpx.

**Spec:** [project_audit/all_issues_found.md](file:///c:/Projects/Anveshaka/project_audit/all_issues_found.md)

## Global Constraints

- **Explicit boundary:** Leave `frontend/`, `Dockerfile`, `frontend/apphosting.yaml`, `frontend/firebase.json`, and all frontend/deployment issues (`F-01`–`F-20`, `D-01`, `D-03`, `D-04`, `T-04`) untouched.
- **Never access `.env` files.**
- **Python 3.13+**, type hints on public functions, Pydantic v2 models (`Field(default_factory=list)` for mutable defaults).
- **TDD Iron Law:** Every behavior fix or new helper gets a failing test verified RED before writing production code, then verified GREEN plus full `pytest` suite pass.
- **Ponytail (`full`):** Smallest complete root-cause fix; extract shared logic rather than duplicating across agents; delete dead code.
- **No `git commit`** unless the user explicitly asks.

## Review Focus

1. **Path traversal variants on Windows & POSIX:** `..%5CREADME.md`, `..%2F..%2FREADME.md`, `foo/bar.md`, `.md` embedded mid-ID (`report.md.bak`), and empty IDs must all be rejected cleanly (`400` in API / `ValueError` in storage) without touching disk outside `REPORTS_DIR`.
2. **Multi-event-loop semaphore contention:** Calling `asyncio.run(...)` multiple times in sequence with `> 10` concurrent tasks contending on `LLM_SEMAPHORE` or `TAVILY_SEMAPHORE` must never raise `RuntimeError: bound to a different event loop`.
3. **DuckDuckGo Lite redirect & short-snippet survival:** Real DDG Lite HTML with `//duckduckgo.com/l/?uddg=...` redirect URLs, missing snippet rows, and 90–150 char snippets must parse accurately and pass quality filtering without letting `javascript:` / relative links through.
4. **Reflection completeness & Round 2 deduplication:** Omitted sub-questions (`0` claims) must never let `all_sufficient` pass, hallucinated `sub_question_id`s must never trigger empty Round 2 searches, and URLs extracted in Round 1 must not be re-extracted/duplicated in Round 2.
5. **Empty-evidence & non-text synthesis resilience:** Zero-evidence `KnowledgeStore` must return a deterministic insufficient-evidence report (no hallucination); `{"type": "thinking", ...}` or `{"text": None}` response blocks must not crash or leak dict reprs; exhausted synthesis retries must raise instead of saving an error banner into SQLite.

---

## Task 1: Loop-Scoped Semaphores, Shared LLM Retry Helper, & Schema/Utils Hygiene (`B-02`, `B-09`, `B-15`, `A-08`, `S-05` prep)

**Files:**
- Modify: `backend/models/model.py:1-24`
- Modify: `backend/schemas/schema.py:1-76`
- Modify: `backend/utils.py:1-39`
- Modify: `backend/main.py:1-24`
- Test: `backend/tests/test_utils.py`, `backend/tests/test_model.py` (create)

**Interfaces:**
- Produces:
  - `get_loop_semaphore(registry: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore], limit: int = 10) -> asyncio.Semaphore` in `backend/models/model.py`
  - `invoke_with_retry(coro_factory: Callable[[], Awaitable[T]], label: str, max_attempts: int = 5, retry_sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> T` in `backend/models/model.py`
  - `ThrottledChat` with `max_retries=2` and semaphore-guarded `_agenerate` + `_astream` in `backend/models/model.py`

- [ ] **Step 1: Write failing tests for loop-scoped semaphore, `invoke_with_retry`, `ThrottledChat`, `schema.py`, and `slugify_topic`**
  - Create `backend/tests/test_model.py`:
    - `test_get_loop_semaphore_isolates_across_event_loops`: runs two sequential `asyncio.run(...)` calls each spawning 12 concurrent tasks contending on the same `WeakKeyDictionary` registry and asserts no `RuntimeError`.
    - `test_invoke_with_retry_retries_transient_then_succeeds`: fails twice with `RuntimeError("429")` then returns `"ok"` on attempt 3 using a no-op `retry_sleep`.
    - `test_invoke_with_retry_does_not_retry_permanent_auth_or_value_error`: raises `ValueError` or `"401 Unauthorized"` and asserts `attempts == 1`.
    - `test_throttled_chat_max_retries_capped`: asserts `chat.max_retries <= 2`.
  - Update `backend/tests/test_utils.py`:
    - Fix `test_slugify_with_query_only` (`L21`) to assert `"impact" in slug and "mephentermine" in slug and "digestion" in slug` (non-tautological).
    - Add `test_slugify_punctuation_only_entities_falls_back_to_query`: `slugify_topic("Quantum cryptography basics", entities=["???", "!!!"])` returns `"quantum_cryptography_basics"` instead of `"research_report"`.
- [ ] **Step 2: Run tests to verify RED**
  - Run: `.venv\Scripts\pytest.exe backend/tests/test_model.py backend/tests/test_utils.py -v`
  - Expected: FAIL (`ImportError` for `get_loop_semaphore` / `invoke_with_retry`, `test_slugify_punctuation_only_entities_falls_back_to_query` returns `"research_report"`).
- [ ] **Step 3: Implement Task 1 changes**
  - In `backend/models/model.py`: add `get_loop_semaphore` (`WeakKeyDictionary`), `invoke_with_retry` (skips retry on `ValueError`/`TypeError` or obvious 400/401/403 client errors, raises last exception after `max_attempts`), set `max_retries=2` on `chat`, and guard both `_agenerate` and `_astream` with `get_loop_semaphore(_LLM_SEMAPHORES, 10)`.
  - In `backend/schemas/schema.py`: remove unused `List`, change `suggested_angles: list[str] = Field(default_factory=list)`, update comment `# e.g. "sq_1_r1_q1"`.
  - In `backend/utils.py`: if `entities` cleans to empty `words`, fall back to cleaning `query` (and apply stop-word filtering on fallback).
  - In `backend/main.py`: `query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else DEFAULT_QUERY`.
- [ ] **Step 4: Run tests to verify GREEN**
  - Run: `.venv\Scripts\pytest.exe backend/tests/test_model.py backend/tests/test_utils.py -v`
  - Expected: All PASS.

---

## Task 2: SQLite Persistence Hardening, Connection Closing & Path Containment (`S-01`, `B-01`, `B-06`, `B-07`, `B-12`, `B-14`)

**Files:**
- Modify: `backend/storage.py:1-212`
- Modify: `backend/tests/test_storage.py:1-76`

**Interfaces:**
- Produces:
  - `validate_dossier_id(raw_id: str) -> str` in `backend/storage.py` (strips trailing `.md`, rejects empty/`..`/`/`/`\`/non-`[a-zA-Z0-9._-]`, raises `ValueError`)
  - `safe_resolve_under(base_dir: str, filename: str) -> Path` in `backend/storage.py` (ensures resolved target stays strictly inside resolved `base_dir`, raises `ValueError`)
  - `get_default_reports_dir() -> str` in `backend/storage.py`
  - `SQLiteDossierStore` (removes dead `BaseDossierStore` YAGNI ABC, wraps all `sqlite3.connect(..., timeout=30.0)` with `contextlib.closing`, sets `PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;`, applies `DOSSIER_DB_PATH` only when `storage_dir is None`, ensures DB parent dir exists, adds `list_dossier_summaries(limit: int = 50) -> list[dict]` using `LENGTH(CAST(report_markdown AS BLOB))` + NULL `or 0` guards)

- [ ] **Step 1: Write failing tests in `backend/tests/test_storage.py`**
  - `test_validate_dossier_id_rejects_traversal`: tests `"../README.md"`, `"..\\README"`, `"a/b"`, `"foo..bar"`, `""` raise `ValueError`; `"my_report.md.bak"` strips only trailing `.md`.
  - `test_get_and_delete_dossier_reject_traversal`: `await temp_store.get_dossier("../README.md")` and `delete_dossier("..\\README.md")` raise `ValueError`.
  - `test_dossier_db_path_does_not_override_explicit_storage_dir`: sets `DOSSIER_DB_PATH` env var via `monkeypatch`, constructs `SQLiteDossierStore(storage_dir=str(tmp_path))`, verifies DB is created inside `tmp_path`.
  - `test_sqlite_wal_and_no_leaked_file_locks`: saves and reads dossiers, verifies `PRAGMA journal_mode` is `wal`, and on Windows verifies `tmp_path` DB/files can be cleanly deleted without `PermissionError` (confirming connections closed).
  - `test_list_dossier_summaries_and_null_guards`: inserts a row with NULL `sources_count`/`claims_count`/`rounds_executed`/`read_time_minutes`, verifies `get_dossier` & `list_dossier_summaries` return valid defaults and accurate `size_bytes`.
- [ ] **Step 2: Run tests to verify RED**
  - Run: `.venv\Scripts\pytest.exe backend/tests/test_storage.py -v`
  - Expected: FAIL (`ImportError` / `AttributeError` / unclosed connection or traversal not rejected).
- [ ] **Step 3: Implement Task 2 changes in `backend/storage.py`**
  - Add `validate_dossier_id`, `safe_resolve_under`, `get_default_reports_dir`.
  - Replace `BaseDossierStore` with concrete `SQLiteDossierStore` (still returned by `get_dossier_store()`).
  - Wrap all SQLite connections in `contextlib.closing(sqlite3.connect(self.db_path, timeout=30.0))` and set `WAL` + `NORMAL` in `_init_db()`.
  - Apply `validate_dossier_id` + `safe_resolve_under` in `save_dossier`, `get_dossier`, `delete_dossier`.
  - Add `list_dossier_summaries(limit: int = 100)` querying metadata + `LENGTH(CAST(report_markdown AS BLOB)) AS size_bytes` without pulling full markdown blobs, and add `or 0` NULL guards in `_row_to_record`.
- [ ] **Step 4: Run tests to verify GREEN**
  - Run: `.venv\Scripts\pytest.exe backend/tests/test_storage.py -v`
  - Expected: All PASS.

---

## Task 3: FastAPI Security, SSE Lifecycle, `dossier_id`, ISO Dates & Isolated API Tests (`S-01`, `S-02`, `S-04`, `B-04`, `B-05`, `B-06`, `B-08`, `B-11`, `B-12`, `D-02`, `T-01`, `T-03`)

**Files:**
- Modify: `backend/api.py:1-353`
- Modify: `backend/tests/test_api.py:1-31`

**Interfaces:**
- Consumes: `validate_dossier_id`, `safe_resolve_under`, `get_default_reports_dir`, `SQLiteDossierStore.list_dossier_summaries` from `backend/storage.py`; `GEMINI_API_KEY`, `TAVILY_API_KEY` from `backend/config.py`
- Produces:
  - `POST /research` returning `ResearchResponse(query, report, dossier_id)` with sanitized `500` error detail
  - `GET /research/stream` with `REQUEST_TIMEOUT` guard, `dossier_id` on `"END"`, clean `astream` completion, `await`ed task cancellation, sanitized SSE `error` payload
  - `GET /reports` with ISO-8601 `modified` for both SQLite and disk files, using `list_dossier_summaries` and `asyncio.to_thread` for disk backfill
  - `GET /reports/{filename}` enforcing `validate_dossier_id` (`400` on traversal) and `safe_resolve_under` (`asyncio.to_thread` disk fallback)
  - `GET /health/ready` verifying API key presence (`503` when missing)

- [ ] **Step 1: Write failing isolated API tests in `backend/tests/test_api.py`**
  - Add `autouse` fixture isolating `get_dossier_store()` and `api.REPORTS_DIR` to `tmp_path` (`T-01`).
  - `test_cors_does_not_allow_wildcard_by_default`: verifies `Access-Control-Allow-Origin` is not `"*"` for `https://evil.example`.
  - `test_readiness_returns_503_when_api_keys_missing` and `test_readiness_returns_200_when_configured`.
  - `test_get_report_rejects_path_traversal`: `GET /reports/..%5CREADME.md` and `..%2FREADME.md` return `400`.
  - `test_list_reports_uses_iso_modified_for_disk_and_db_records`: writes one DB dossier and one loose `.md` file; asserts `list_reports` returns valid ISO-8601 timestamps for both (parsable by `datetime.fromisoformat`) and no absolute filesystem paths leaked (`path` is filename only or relative).
  - `test_post_research_returns_dossier_id_and_sanitizes_errors`: mocks `research_graph.ainvoke` returning `report_markdown` + `dossier_id`, asserts both returned; mocks `RuntimeError("secret /path/key")` and asserts `500` detail does not leak raw exception string.
  - `test_stream_research_emits_dossier_id_and_handles_timeout_and_error`: mocks `research_graph.astream`, verifies SSE `"END"` event includes `dossier_id`; verifies exception emits sanitized `{"error": ...}`; verifies timeout emits error event cleanly.
- [ ] **Step 2: Run tests to verify RED**
  - Run: `.venv\Scripts\pytest.exe backend/tests/test_api.py -v`
  - Expected: FAIL on traversal returning `404` instead of `400`, disk `modified` being float string, missing `dossier_id`, CORS wildcard, `503` readiness, raw error leaks.
- [ ] **Step 3: Implement Task 3 changes in `backend/api.py`**
  - Configure CORS from `os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")`.
  - Use `get_default_reports_dir()` for `REPORTS_DIR`.
  - Check `GEMINI_API_KEY` & `TAVILY_API_KEY` in `readiness()`.
  - Include `dossier_id` in `ResearchResponse` and `final_payload`; sanitize `500` and SSE `error` payloads.
  - Wrap `execute_graph()` in `asyncio.wait_for(..., timeout=REQUEST_TIMEOUT)`, avoid premature `return` inside `async for astream`, and `await` cancelled `task` with `contextlib.suppress(asyncio.CancelledError)` in `finally` (removing unconditional `sleep(0.5)`).
  - Use `store.list_dossier_summaries(limit=100)` + `asyncio.to_thread` for disk `glob`/`stat`/`read`, standardize `modified` to `datetime.fromtimestamp(stat.st_mtime).isoformat()`, and enforce `validate_dossier_id` + `safe_resolve_under` in `get_report`.
  - Use `int(os.getenv("PORT", "8000"))` in `if __name__ == "__main__":`.
- [ ] **Step 4: Run tests to verify GREEN**
  - Run: `.venv\Scripts\pytest.exe backend/tests/test_api.py -v`
  - Expected: All PASS.

---

## Task 4: Search Executor Reliability, URL Hygiene, Authority Host Check & DDG Fallback (`S-03`, `B-02`, `A-01`, `A-02`, `A-03` part, `A-11`, `T-02`)

**Files:**
- Modify: `backend/agents/search_executor.py:1-231`
- Modify: `backend/tests/test_search_executor.py:1-110`

**Interfaces:**
- Consumes: `get_loop_semaphore` from `backend/models/model.py`, `TAVILY_API_KEY` from `backend/config.py`
- Produces: Hardened `_canonicalize_url(url: str) -> str`, `_is_valid_http_url(url: str) -> bool`, `_compute_authority_score(url: str, base_score: float = 0.5) -> float`, `_parse_ddg_lite_html(page: str, max_results: int = 5) -> List[Dict[str, Any]]`, `execute_and_clean_searches(...)`

- [ ] **Step 1: Write failing tests in `backend/tests/test_search_executor.py`**
  - `test_canonicalize_url_normalizes_scheme_host_fragments_and_utm`: strips `#section`, lowercases `HTTPS://Example.COM/Path`, strips `utm_*` and `_TRACKING_PARAMS` even when query has no other params.
  - `test_compute_authority_score_checks_host_only`: `https://spam.example/?ref=arxiv.org` and `https://evil.com/nature.com.html` do **not** get `+0.3`, while `https://arxiv.org/abs/123` and `https://sub.stanford.edu/paper` do.
  - `test_is_low_quality_content_allows_numeric_benchmarks_and_code`: a 250-char quantitative benchmark / nutrition table with digits and pipes passes.
  - `test_parse_ddg_lite_html_unwraps_uddg_and_handles_missing_snippets`: real DDG Lite markup with `//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fpage&rut=...`, reordered `class`/`href` attributes, and an ad row without snippet parses clean `https://` URLs with aligned snippets.
  - `test_ddg_fallback_short_snippet_survives_execute_and_clean_searches` (`T-02` fix): mocks `_execute_ddg_fallback` returning a realistic 120-char DDG snippet and asserts `len(results) == 1` and `sq.status == "executed"`.
  - `test_execute_and_clean_searches_handles_none_fields_and_unsafe_urls`: Tavily returns `{"results": [{"url": "javascript:alert(1)", ...}, {"url": "https://ok.com", "title": None, "score": None, "content": "..."}]}` and `{"results": None}`; asserts unsafe URL dropped, `None` fields coerced safely without crashing.
- [ ] **Step 2: Run tests to verify RED**
  - Run: `.venv\Scripts\pytest.exe backend/tests/test_search_executor.py -v`
  - Expected: FAIL on host spoofing, `#fragment`, numeric table rejection, DDG short snippet dropped, `score=None` `TypeError`, unsafe scheme accepted.
- [ ] **Step 3: Implement Task 4 changes in `backend/agents/search_executor.py`**
  - Replace module-level `TAVILY_SEMAPHORE` with `get_loop_semaphore(_TAVILY_SEMAPHORES, 10)` and lazy `_get_tavily_client()` passing `TAVILY_API_KEY` from `config`.
  - Implement `_is_valid_http_url` (`scheme in ("http", "https")` and non-empty `netloc`), update `_canonicalize_url` (lowercase scheme/netloc, drop fragment, strip tracking + `utm_*` params), and update `_compute_authority_score` to match `urlparse(url).netloc.lower()` (`host == auth or host.endswith(auth)` for TLD suffixes / `host.endswith("." + auth)` for domains).
  - Update `_is_low_quality_content` to check `c.isalnum()` over non-whitespace characters (`min_alnum_ratio` / `min_alpha_ratio` signature preserved for existing tests!).
  - Implement `_parse_ddg_lite_html` using stdlib `html.parser.HTMLParser` (extracting row-aligned `<a class="result-link">` + `<td class="result-snippet">`, unwrapping `uddg` query param from DDG redirect URLs, keeping only valid `http(s)` URLs).
  - Skip redundant `"basic"` retry when `depth == "basic"`; guard `None` fields in `execute_and_clean_searches`; pass `min_length=60` to `_is_low_quality_content` for `provider == "duckduckgo"`.
- [ ] **Step 4: Run tests to verify GREEN**
  - Run: `.venv\Scripts\pytest.exe backend/tests/test_search_executor.py -v`
  - Expected: All PASS.

---

## Task 5: Query Synthesizer, Sub-Question Generator & Search Query Generator Hardening (`S-05`, `A-08`, `A-09`, `A-10`, `A-12` part, `T-03`)

**Files:**
- Modify: `backend/agents/query_synthesizer.py:1-95`
- Modify: `backend/agents/subquestion_generator.py:1-142`
- Modify: `backend/agents/search_query_generator.py:1-177`
- Create: `backend/tests/test_query_synthesizer.py`
- Create: `backend/tests/test_subquestion_generator.py`
- Modify: `backend/tests/test_search_query_gen.py:1-74`

**Interfaces:**
- Consumes: `invoke_with_retry` from `backend/models/model.py`
- Produces: Hardened `synthesize_query(query: str) -> QuerySynthesis`, `generate_sub_questions(synthesis: QuerySynthesis) -> list[SubQuestion]`, `generate_search_queries(...) -> List[SearchQuery]`

- [ ] **Step 1: Write failing unit tests across the three test files**
  - `backend/tests/test_query_synthesizer.py`:
    - `test_synthesize_query_places_query_in_user_message_and_pins_original_query`: mocks `chat.with_structured_output`, asserts `"user"` message contains `query`, `"system"` message does NOT contain `query`, and returned `original_query == query` even if LLM alters it.
    - `test_synthesize_query_rejects_blank_query`: blank string raises `ValueError`.
    - `test_synthesize_query_returns_none_or_fallback_on_failure` (let's pin: `synthesize_query` raises or returns `None`? Wait: Task 6 `graph.py` can fall back cleanly if `None` OR `synthesize_query` returns `None` cleanly on exhausted retries — wait: keep `synthesize_query(...) -> Optional[QuerySynthesis]` signature compatible and test `None` on failure + `graph.py` fallback!).
  - `backend/tests/test_subquestion_generator.py`:
    - `test_single_question_skips_llm_and_returns_one_sq`.
    - `test_multi_question_deduplicates_drops_blank_and_caps_at_6`: mocks LLM returning blank text, case-duplicate text, and 9 items; asserts sorted ascending by priority, deduplicated, non-blank, `len <= 6`, sequential `sq_1..sq_N`.
  - `backend/tests/test_search_query_gen.py`:
    - `test_generate_search_queries_empty_sub_questions_skips_llm`: mocks `chat`, asserts 0 LLM calls and `[]`.
    - `test_generate_search_queries_filters_excluded_blank_and_duplicate_queries`: mocks LLM returning an excluded query (differing only in case/whitespace), a duplicate, and a blank query; asserts all filtered out and `_coverage_check_and_fill` varies fallback when `sq.text` is already in `exclude_queries`.
- [ ] **Step 2: Run tests to verify RED**
  - Run: `.venv\Scripts\pytest.exe backend/tests/test_query_synthesizer.py backend/tests/test_subquestion_generator.py backend/tests/test_search_query_gen.py -v`
  - Expected: FAIL (`query` in system message, blank/dup/9 sub-questions not filtered/capped, `generate_search_queries([])` invokes LLM, excluded queries not filtered).
- [ ] **Step 3: Implement Task 5 changes**
  - `query_synthesizer.py`: validate `query.strip()`, separate static `SYSTEM_PROMPT` (with complete intent examples) and `("user", f"User Query:\n{query}")`, pin `result.original_query = query`, use `invoke_with_retry`, remove `__main__` smoke test block.
  - `subquestion_generator.py`: specify `priority (integer starting at 1 where 1 is highest/foundational priority)` in prompt, strip/drop blank items, deduplicate normalized text, cap at `6` sub-questions, use `invoke_with_retry`.
  - `search_query_generator.py`: early-return `[]` when `not sub_questions`, omit empty `suggested_angles` block, unify prompt wording (`"at least 2"`), programmatically filter empty / intra-batch duplicate / `exclude_queries` (case-insensitive stripped), vary fallback query if `sq.text` is already excluded, use `invoke_with_retry`.
- [ ] **Step 4: Run tests to verify GREEN**
  - Run: `.venv\Scripts\pytest.exe backend/tests/test_query_synthesizer.py backend/tests/test_subquestion_generator.py backend/tests/test_search_query_gen.py -v`
  - Expected: All PASS.

---

## Task 6: Content Processor, KnowledgeStore, Reflection, Report Synthesizer & Graph Orchestration (`A-03`–`A-08`, `A-12`, `B-10`, `B-13`, `B-14`, `T-03`)

**Files:**
- Modify: `backend/agents/knowledge_store.py:1-95`
- Modify: `backend/agents/content_processor.py:1-155`
- Modify: `backend/agents/reflection.py:1-100`
- Modify: `backend/agents/report_synthesizer.py:1-121`
- Modify: `backend/graph.py:1-243`
- Modify: `backend/tests/test_knowledge_store.py`
- Modify: `backend/tests/test_content_processor.py`
- Modify: `backend/tests/test_report_synthesizer.py`
- Modify: `backend/tests/test_adaptive_routing.py`
- Create: `backend/tests/test_reflection.py`
- Create: `backend/tests/test_graph.py`

**Interfaces:**
- Consumes: `invoke_with_retry` from `backend/models/model.py`
- Produces:
  - `KnowledgeStore.seen_urls_for(sub_question_id: str) -> Set[str]`, `unique_sources_count(sub_question_id: str) -> int`, deduplicated `add_evidence`, URL-inclusive `evidence_summary_for`
  - `extract_evidence(sub_questions, search_results, seen_urls_by_sq: Optional[Dict[str, Set[str]]] = None) -> List[Evidence]` (sorted by `score` descending, content truncated to `8000` chars)
  - `reflect(store: KnowledgeStore) -> List[SubQuestionVerdict]` (validates all `store.sub_questions` IDs, drops unknown IDs)
  - `synthesize_report(query: str, store: KnowledgeStore) -> str` (insufficient-evidence deterministic output, clean `_extract_text_content`, deterministic References fallback if missing, raises `RuntimeError` on failure)
  - `graph.py`: fallback if `synthesize_query` returns `None`, passes `seen_urls_by_sq` to `extract_evidence`, `rounds_executed = max(1, state.get("round_num", 1) - 1)`, `dossier_id=""` if `save_dossier` fails, no duplicate CLI file write in `run_research()`

- [ ] **Step 1: Write failing tests across `test_knowledge_store.py`, `test_content_processor.py`, `test_reflection.py`, `test_report_synthesizer.py`, `test_adaptive_routing.py`, and `test_graph.py`**
  - `test_knowledge_store.py`: test `add_evidence` deduplicates identical `(sub_question_id, source_url, claim)` and ignores unknown `sub_question_id` (when valid IDs exist), `seen_urls_for`, `unique_sources_count`, and `evidence_summary_for` includes `source_url`. (Update tests for deleted dead `has_zero_evidence`/`coverage_summary`.)
  - `test_content_processor.py`: test `extract_evidence` sorts `SearchResult` by `score` descending before slicing `[:6]`, skips URLs in `seen_urls_by_sq`, truncates oversized `sr.content` (`> 8000` chars), and skips blank/duplicate claims.
  - `test_reflection.py`: test `_build_coverage_block` includes `Unique sources:` and URLs; test `reflect()` fills omitted `sq.id` (`"needs_more"` when 0 evidence, `"sufficient"`/`"needs_more"` normalized) and drops hallucinated `sq_99`; test empty `sub_questions` returns `[]`.
  - `test_report_synthesizer.py`: test `_extract_text_content` skips `{"type": "thinking", ...}` and `{"text": None}`; test `synthesize_report` returns explicit insufficient-evidence report when `store.evidence` is empty (without calling LLM); test `synthesize_report` raises `RuntimeError` when all LLM retries fail; test `synthesize_report` appends deterministic References if LLM omits them.
  - `test_adaptive_routing.py`: add tests for `round_num > MAX_ROUNDS`, all-`sufficient` termination, `single_question` + `moderate` scope continuing when `needs_more`, and invalid `MAX_ROUNDS` env fallback.
  - `test_graph.py`: test `report_node` records `rounds_executed == 1` after 1 round and `dossier_id == ""` when `save_dossier` raises; test `extract_claims_node` passes `seen_urls_by_sq` across rounds; test `synthesize_node` fallback when `synthesize_query` returns `None`.
- [ ] **Step 2: Run tests to verify RED**
  - Run: `.venv\Scripts\pytest.exe backend/tests/test_knowledge_store.py backend/tests/test_content_processor.py backend/tests/test_reflection.py backend/tests/test_report_synthesizer.py backend/tests/test_adaptive_routing.py backend/tests/test_graph.py -v`
  - Expected: FAIL on all new assertions.
- [ ] **Step 3: Implement Task 6 changes**
  - Update `knowledge_store.py`, `content_processor.py`, `reflection.py`, `report_synthesizer.py`, and `graph.py` cleanly.
- [ ] **Step 4: Run tests to verify GREEN**
  - Run: `.venv\Scripts\pytest.exe backend/tests/test_knowledge_store.py backend/tests/test_content_processor.py backend/tests/test_reflection.py backend/tests/test_report_synthesizer.py backend/tests/test_adaptive_routing.py backend/tests/test_graph.py -v`
  - Expected: All PASS.

---

## Task 7: Repository Scripts, Python Tooling & Documentation Hygiene (`B-03`, `D-05` Python-side)

**Files:**
- Modify: `personal_run/my_use.py`
- Modify: `backend/test_stream.py`
- Modify: `pyproject.toml`
- Modify: `pyrightconfig.json`
- Modify: `README.md:100-189`

- [ ] **Step 1: Verify `personal_run/my_use.py` fails to import currently (RED)**
  - Run: `.venv\Scripts\python.exe -c "import runpy; runpy.run_path('personal_run/my_use.py', run_name='not_main')"`
  - Expected: FAIL with `ModuleNotFoundError: No module named 'schemas'`.
- [ ] **Step 2: Implement Task 7 fixes**
  - Replace `personal_run/my_use.py` duplicated graph with a minimal wrapper pointing `sys.path` to `backend/` and calling `graph.run_research`.
  - Rename `def test_stream()` in `backend/test_stream.py` to `def stream_demo()` so pytest never collects it as an assertionless test.
  - Add `"anyio>=4.0.0"` and `"httpx>=0.27.0"` to `[dependency-groups] dev` in `pyproject.toml`.
  - Scope `pyrightconfig.json` (`pythonVersion: "3.13"`, `include: ["backend"]`, `exclude: ["**/__pycache__", ".venv", "frontend", "personal_run"]`, `typeCheckingMode: "basic"`).
  - Remove stale references to non-existent `backend/app.py` and `backend/models/web_client.py` in `README.md`.
- [ ] **Step 3: Verify `my_use.py` imports cleanly and full recursive `pytest` passes**
  - Run: `.venv\Scripts\python.exe -c "import runpy; runpy.run_path('personal_run/my_use.py', run_name='not_main')"` and `.venv\Scripts\pytest.exe -v`
  - Expected: Clean import (exit 0) and full `pytest` suite passes with 0 failures.
