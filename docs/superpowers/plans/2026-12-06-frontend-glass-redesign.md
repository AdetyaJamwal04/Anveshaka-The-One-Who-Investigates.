# Anveshaka Frontend Liquid Glass Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Do **not** run `git commit` unless explicitly requested.

**Goal:** Redesign the entire Next.js 15 frontend with Apple-inspired Liquid Glass surfaces, rounded bubbles, subtle prism-tinting, spring animations, and Option 1 pure-calm minimum telemetry, while fixing all frontend/proxy audit issues (`F-01`–`F-20`, `D-04`, `T-04`) and verifying with recursive Jest/RTL, TypeScript, ESLint, and Next.js production build checks.

**Architecture:** Establish shared formatting/validation helpers and hardened Next.js API proxies first, then build the Liquid Glass CSS token/typography/print system (`globals.css`, `ThemeProvider`, `layout.tsx`), then build the shared UI chrome (`Navbar`, `ThemeToggle`, `PipelineTracker`, `ExportPdfButton`) while removing dead telemetry components (`LiveActivity`, `ResearchFacets`), and finally re-implement the 4 pages (`page.tsx`, `research/page.tsx`, `reports/page.tsx`, `report/[id]/page.tsx`) with full Jest/RTL test coverage per task.

**Tech Stack:** Next.js 16 (App Router), React 19, TypeScript 5, Tailwind CSS v4, `lucide-react`, `react-markdown`, `remark-gfm`, `html2pdf.js`, Jest 30, React Testing Library.

**Spec:** [docs/superpowers/specs/2026-12-06-frontend-glass-redesign-design.md](file:///c:/Projects/Anveshaka/docs/superpowers/specs/2026-12-06-frontend-glass-redesign-design.md) & [project_audit/all_issues_found.md](file:///c:/Projects/Anveshaka/project_audit/all_issues_found.md)

## Global Constraints

- **Scope boundary:** Leave `backend/`, `Dockerfile`, `frontend/apphosting.yaml`, and `frontend/firebase.json` untouched.
- **Never access `.env` files.**
- **No AI slop:** Restrained translucent glass (`backdrop-filter: blur` + hairline specular border + subtle prism sheen), no neon glow spam, no emoji badges, no terminal/node/round jargon in customer UI.
- **Minimum telemetry (Option 1):** Live research shows only the 4-phase calm progress pill (`Understanding` → `Searching` → `Verifying` → `Writing`), concise status text, and optional source count — no `Execution Log`, no `Decomposed Facets`, no `sq_1` IDs, no round/query counters.
- **Accessibility & Motion:** Respect `prefers-reduced-motion`, use single `<h1>` per page, `5 <= query.trim().length <= 1000` validation matching backend, and clean `AbortController` / SSE unmount cleanup.
- **Recursive Verification:** After every task, run its unit/integration tests + full Jest suite; at completion run `npm test`, `npm run typecheck`, `npm run lint`, and `npm run build` in `frontend/`.

## Review Focus

1. **Hydration & Light/Dark System Theme:** `ThemeProvider` with `localStorage = "light"` and OS light mode (`theme === "system"`) must resolve `resolvedTheme === "light"` with zero React hydration warnings.
2. **Proxy Path Traversal & Upstream Error Propagation:** `/api/reports/..%5CREADME` and `..%2FREADME` must return `400`; `/api/reports` on backend `500` or network failure must return `502`/`503` (never `200 []`); `/api/reports/[id]?raw=1` must serve `text/markdown` content instead of JSON.
3. **SSE Lifecycle & Pure-Calm Stage Mapping:** Leaving `/research` mid-stream or clicking `"Stop"` / `"New Research"` must close `EventSource` immediately; `generate_queries` followed by `execute_searches` must keep `"Searching"` active until search completes; an `END` event with empty `report` must show a recoverable error.
4. **Markdown Typography, Outline ToC & Dark-Mode PDF Export:** Reports must render styled headings, lists (`ul`/`ol`), tables, code blocks, and print banners; Outline links must match rendered heading `id`s (ignoring `#` inside fenced code blocks); PDF export must force light-mode colors without `window.alert()`.
5. **Archive Date Parsing & Non-ASCII Query Filtering:** Both ISO-8601 DB timestamps and Unix epoch float strings must format to real dates (never `"Jan 1, 1970"`), and filtering must match `report.query`.

---

## Task 1: Tooling Hygiene, Shared Formatters & API Client (`D-04`, `F-03`, `F-07` slug, `F-16`, `F-18`, `F-20`)

**Files:**
- Modify: `frontend/package.json`
- Replace: `frontend/jest.config.js` -> `frontend/jest.config.mjs` (ESM config so `npm run lint` passes)
- Delete: `frontend/playwright.config.ts` (broken `./e2e` config, unused)
- Modify: `frontend/next.config.ts` (remove hardcoded LAN/WSL IPs, optional `ALLOWED_DEV_ORIGINS` env)
- Create: `frontend/lib/format.ts`
- Modify: `frontend/lib/api.ts`
- Create: `frontend/lib/format.test.ts`
- Create: `frontend/lib/api.test.ts`

**Interfaces:**
- Produces in `frontend/lib/format.ts`:
  - `formatReportTitle(filename: string): string`
  - `formatReportDate(timestampStr: string): string` (handles numeric epoch seconds AND ISO-8601 strings; returns `"Archived"` on invalid input)
  - `slugifyHeading(text: string): string` (strips inline markdown syntax and normalizes anchor IDs)
  - `extractMarkdownHeadings(markdown: string): Array<{ id: string; text: string; level: number }>` (skips fenced code blocks, deduplicates repeated IDs with `-2`, `-3`)
- Produces in `frontend/lib/api.ts`:
  - `healthCheck()`, `listReports()`, `getReport(filename)`, `streamResearch(query, onEvent, onError, onComplete)` (surfaces malformed SSE payloads via `onError` after parse failure rather than silently logging only).

- [ ] **Step 1: Write failing tests in `frontend/lib/format.test.ts` and `frontend/lib/api.test.ts`**
  - Test `formatReportTitle` strips `.md`, timestamp suffix, underscores, capitalizes words.
  - Test `formatReportDate` parses `"2026-12-05T10:30:00"` (year `2026`, NOT `1970`) and `"1764924000"` (`2025`/`2026`) and returns `"Archived"` for invalid strings.
  - Test `extractMarkdownHeadings` skips `# comment` inside ```` ```bash ```` blocks and generates matching `slugifyHeading` IDs (including duplicate headings).
  - Test `streamResearch` handles `END`, `error` payload, and malformed JSON calling `onError`.
  - Test `listReports` throws on non-OK HTTP `502` response.
- [ ] **Step 2: Run Jest to verify RED**
  - Run: `npx jest lib/format.test.ts lib/api.test.ts --no-cache` (in `frontend/`)
  - Expected: FAIL (`Cannot find module '@/lib/format'`, `streamResearch` silent on malformed JSON).
- [ ] **Step 3: Implement `package.json`, `jest.config.mjs`, `next.config.ts`, `lib/format.ts`, and `lib/api.ts`**
  - Update `package.json` scripts (`"test": "jest"`, `"typecheck": "tsc --noEmit"`), remove unused `msw`, `ts-node`, `@playwright/test`.
  - Replace `jest.config.js` with ESM `jest.config.mjs` (plus `moduleNameMapper: { '^@/(.*)$': '<rootDir>/$1' }` if needed for Jest path resolution!).
  - Remove `playwright.config.ts` and hardcoded dev IPs in `next.config.ts`.
  - Implement `lib/format.ts` and update `lib/api.ts`.
- [ ] **Step 4: Run `npm test` to verify GREEN**
  - Run: `npm test -- --watchAll=false lib/format.test.ts lib/api.test.ts`
  - Expected: PASS.

---

## Task 2: Hardened Next.js API Proxy Routes (`S-01` proxy, `S-04`, `F-02`, `F-06`, `F-12`, `F-14`)

**Files:**
- Modify: `frontend/app/api/health/route.ts`
- Modify: `frontend/app/api/reports/route.ts`
- Modify: `frontend/app/api/reports/[filename]/route.ts`
- Modify: `frontend/app/api/research/stream/route.ts`
- Create: `frontend/app/api/routes.test.ts`

**Interfaces:**
- `GET /api/health`: checks `res.ok`, `cache: "no-store"`, `AbortSignal.timeout(10000)`, returns `503` if backend `!res.ok` or throws.
- `GET /api/reports`: checks `res.ok` and `Array.isArray(data)`, returns `502` on upstream error / invalid shape and `503` on network failure (never `200 []`).
- `GET /api/reports/[filename]`: validates `filename` against `/^[a-zA-Z0-9._-]+$/` rejecting `..` (`400`), propagates `404` vs `502`, and when `?raw=1` returns `data.content` with `Content-Type: text/markdown; charset=utf-8` and `Content-Disposition: attachment; filename="..."`.
- `GET /api/research/stream`: validates `5 <= query.trim().length <= 1000`, forwards stream, and emits sanitized `sseError(...)` without exposing `BACKEND` URL or raw error internals.

- [ ] **Step 1: Write failing route handler tests in `frontend/app/api/routes.test.ts`**
  - Test `reports/route.ts` returns `502` on upstream `500`, `503` on fetch rejection (never `200 []`).
  - Test `reports/[filename]/route.ts` returns `400` for `..%5CREADME.md` / `foo..bar` / `a/b`, returns `text/markdown` attachment when `?raw=1`, and returns `502` on backend `500`.
  - Test `health/route.ts` returns `503` when backend returns `503`.
  - Test `research/stream/route.ts` rejects `< 5` and `> 1000` char queries and never leaks `127.0.0.1:8000` / `BACKEND` in SSE error text.
- [ ] **Step 2: Run Jest to verify RED**
  - Run: `npm test -- --watchAll=false app/api/routes.test.ts`
  - Expected: FAIL (`reports` returns `200 []`, traversal forwards to fetch, `?raw=1` returns JSON, `stream` leaks `127.0.0.1:8000`).
- [ ] **Step 3: Implement all 4 route handlers**
- [ ] **Step 4: Run Jest to verify GREEN**
  - Run: `npm test -- --watchAll=false app/api/routes.test.ts`
  - Expected: All PASS.

---

## Task 3: Liquid Glass Design System, Typography & ThemeProvider Fix (`F-01`, `F-08`, `F-09`)

**Files:**
- Modify: `frontend/app/globals.css`
- Modify: `frontend/app/layout.tsx`
- Modify: `frontend/components/ThemeProvider.tsx`
- Create: `frontend/components/ThemeProvider.test.tsx`

**Interfaces:**
- Produces in `globals.css`:
  - Complete Tailwind v4 `@theme` + `:root` / `.dark` variables including `--surface-secondary`, `--amber`, `--amber-subtle`, `--glass-bg`, `--glass-bg-elevated`, `--glass-border`, `--glass-specular`, `--prism-gradient`.
  - `.glass-surface`, `.glass-bubble`, `.glass-pill`, `.glass-prism-ring` utilities with `backdrop-filter: blur(22px) saturate(180%)` + `@media (prefers-reduced-motion: reduce)` spring-motion rules (`animate-glass-in`, `animate-prism-shift`).
  - Complete `.prose-ledger` & `.report-content` rules (`h1`–`h6`, `p`, `ul`, `ol`, `li`, `blockquote`, `code`, `pre`, `table`, `th`, `td`, `hr`, `img`, `a`) + `@media print` / `.print-dossier-banner` rules.
- Produces in `ThemeProvider.tsx`:
  - Safe SSR initialization (`"system"` initially, reading `localStorage` in `useEffect` / `mounted` state so SSR and initial client render match with zero hydration mismatch), and fixed `resolvedTheme` returning `"light"` when OS is light under `"system"`.

- [ ] **Step 1: Write failing `ThemeProvider` & CSS contract tests in `frontend/components/ThemeProvider.test.tsx`**
  - Test `theme === "system"` with `matchMedia({ matches: false })` yields `resolvedTheme === "light"` (currently returns `"dark"`!).
  - Test `theme === "system"` with `matchMedia({ matches: true })` yields `resolvedTheme === "dark"`.
  - Test `setTheme("light")` / `setTheme("dark")` updates `document.documentElement.classList` and persists to `localStorage`.
  - Test `globals.css` defines `surface-secondary`, `amber`, `amber-subtle`, `.report-content`, `.print-dossier-banner`, `@media print`, and `prefers-reduced-motion`.
- [ ] **Step 2: Run Jest to verify RED**
  - Run: `npm test -- --watchAll=false components/ThemeProvider.test.tsx`
  - Expected: FAIL (`resolvedTheme` returns `"dark"` on light OS, missing CSS tokens/classes).
- [ ] **Step 3: Implement `globals.css`, `layout.tsx`, and `ThemeProvider.tsx`**
- [ ] **Step 4: Run Jest to verify GREEN**
  - Run: `npm test -- --watchAll=false components/ThemeProvider.test.tsx`
  - Expected: All PASS.

---

## Task 4: Floating Glass Chrome, Pure-Calm Progress Pill & PDF Export (`F-08`, `F-13`, `F-14`, `F-15`, `F-17`, `F-20`)

**Files:**
- Modify: `frontend/components/Navbar.tsx`
- Modify: `frontend/components/ThemeToggle.tsx` (integrate into `Navbar` cleanly with `mounted` guard!)
- Modify: `frontend/components/PipelineTracker.tsx` (redesigned 4-phase Apple glass capsule: `Understanding`, `Searching`, `Verifying`, `Writing` with Option 1 pure-calm telemetry)
- Modify: `frontend/components/ExportPdfButton.tsx` (fix pagination `["css", "legacy"]`, non-ASCII filename fallback `"report"`, inline error state replacing `alert()`, light-mode CSS custom property reset)
- Delete: `frontend/components/LiveActivity.tsx`, `frontend/components/ResearchFacets.tsx` (removed per Option 1 pure-calm minimum telemetry)
- Create: `frontend/components/Navbar.test.tsx`
- Modify: `frontend/components/PipelineTracker.test.tsx`
- Create: `frontend/components/ExportPdfButton.test.tsx`

**Interfaces:**
- `PipelineTracker` accepts:
  - `stages: Array<{ name: "Understanding" | "Searching" | "Verifying" | "Writing"; status: "pending" | "active" | "completed" }>`
  - `statusText?: string` (concise plain-English phase subtitle)
  - `sourceCount?: number` (optional calm subtle badge, e.g. `"12 sources"` when `> 0`)

- [ ] **Step 1: Write failing tests for `Navbar`, `PipelineTracker`, and `ExportPdfButton`**
  - `Navbar.test.tsx`: renders `<span>` wordmark (never `<h1>`), `Research` and `Library` links, mobile toggle menu, `ThemeToggle` control, zero ESLint comment-textnode issues.
  - `PipelineTracker.test.tsx`: renders 4 plain-English phases (`Understanding`, `Searching`, `Verifying`, `Writing`), highlights active phase with `aria-current="step"`, displays optional `statusText` and `sourceCount` without raw query/round/log telemetry.
  - `ExportPdfButton.test.tsx`: displays inline error message (never `window.alert`) when `.report-content` is missing; generates fallback filename `Anveshaka_report.pdf` for non-ASCII titles; does not use `"avoid-all"` pagebreak mode.
- [ ] **Step 2: Run Jest to verify RED**
  - Run: `npm test -- --watchAll=false components/Navbar.test.tsx components/PipelineTracker.test.tsx components/ExportPdfButton.test.tsx`
  - Expected: FAIL.
- [ ] **Step 3: Implement `Navbar.tsx`, `ThemeToggle.tsx`, `PipelineTracker.tsx`, `ExportPdfButton.tsx` and delete `LiveActivity.tsx` + `ResearchFacets.tsx`**
- [ ] **Step 4: Run Jest to verify GREEN**
  - Run: `npm test -- --watchAll=false components/Navbar.test.tsx components/PipelineTracker.test.tsx components/ExportPdfButton.test.tsx`
  - Expected: All PASS.

---

## Task 5: Pages Redesign & Cross-Layer Contract Fixes (`F-01`–`F-07`, `F-10`–`F-12`, `F-16`, `F-18`, `F-19`, `T-04`)

**Files:**
- Modify: `frontend/app/page.tsx`
- Modify: `frontend/app/research/page.tsx`
- Modify: `frontend/app/reports/page.tsx`
- Modify: `frontend/app/report/[id]/page.tsx`
- Modify: `frontend/lib/types.ts` (align `CalmStage` / clean unused state types)
- Create: `frontend/app/pages.test.tsx`

**Interfaces:**
- `LandingPage` (`app/page.tsx`):
  - Single `<h1>`, pill search bubble (`5 <= trimmed.length <= 1000` validation hint/guard), 3 clickable inquiry pills, 3 capability glass bubbles (no `"Node 01..08"` graph), and `"Recent Reports"` strip with `AbortController` cleanup and total count (`"View all (N)"`).
- `ResearchPage` (`app/research/page.tsx`):
  - Option 1 pure-calm progress: maps backend SSE nodes (`synthesize`/`decompose` → `Understanding`, `generate_queries` → keeps `Searching` active, `execute_searches` → completes `Searching` & activates `Verifying`, `extract_claims` → keeps `Verifying` active, `reflect` → completes `Verifying` & activates `Writing` or loops back to `Searching` if `needs_more`, `report`/`END` → completes all).
  - Closes active `EventSource` via `cleanupRef` on unmount, `"Stop"` button click, `"New Research"` reset, and before starting a new query; resets `dossierId`, `stages`, `error`, `report`, `sourceCount`, and `statusText` together.
  - Handles `event.node === "END"` with empty `report` as an error state; renders completed report inside `.prose-ledger report-content` glass card with `Open in Library` link when `dossierId` is present.
- `ReportsArchivePage` (`app/reports/page.tsx`):
  - Uses `formatReportDate`, `formatReportTitle`, searches across `r.query`, formatted title, and `r.filename`; links `"MD"` download to `/api/reports/${encodeURIComponent(report.filename)}?raw=1`; renders real error state when `listReports()` rejects.
- `ReportViewerPage` (`app/report/[id]/page.tsx`):
  - `AbortController` / `active` fetch cleanup; passes `filename` directly to `getReport` (no double `decodeURIComponent`); renders custom `ReactMarkdown` `h1`/`h2`/`h3` components with deterministic `slugifyHeading` `id`s matching `extractMarkdownHeadings` Outline links; displays `ReportDetail` metadata (`query`, `sources_count`, `read_time_minutes`) when present.

- [ ] **Step 1: Write failing integration tests in `frontend/app/pages.test.tsx`**
  - Landing: rejects `<5` char submission with inline validation hint, shows real total archive count, aborts on unmount.
  - Research: maps SSE events through the 4 calm stages (including `generate_queries` keeping `Searching` active, `reflect` with `needs_more` resetting `Verifying`→`Searching`, and `END` showing `Open in Library` link for `dossier_id`); handles `END` with empty report as error; closes `EventSource` cleanup on unmount and resets `dossierId` on `"New Research"`; zero `Execution Log` / `Iteration Round` / `sq_1` telemetry rendered.
  - Reports Archive: formats ISO dates cleanly (not `"Jan 1, 1970"`), filters by `report.query`, renders `/api/reports/...?raw=1` download href, shows error card when `listReports` rejects.
  - Report Viewer: renders headings with matching `id` attributes for Outline `href="#..."` links (ignoring `#` inside fenced code blocks), does not double-decode `%`, and renders `.prose-ledger.report-content`.
- [ ] **Step 2: Run Jest to verify RED**
  - Run: `npm test -- --watchAll=false app/pages.test.tsx`
  - Expected: FAIL.
- [ ] **Step 3: Implement `types.ts`, `page.tsx`, `research/page.tsx`, `reports/page.tsx`, and `report/[id]/page.tsx`**
- [ ] **Step 4: Run Jest to verify GREEN**
  - Run: `npm test -- --watchAll=false app/pages.test.tsx`
  - Expected: All PASS.

---

## Task 6: Recursive Full-Suite Verification (`npm test`, `tsc`, `eslint`, `next build`)

- [ ] **Step 1: Run complete recursive frontend verification**
  - `npm test -- --watchAll=false` (all Jest suites)
  - `npm run typecheck` (`tsc --noEmit`)
  - `npm run lint` (`eslint` — 0 errors, 0 warnings)
  - `npm run build` (`next build` production verification)
- [ ] **Step 2: Verify backend `pytest` remains untouched and green**
  - `.venv\Scripts\pytest.exe -v` (`96 passed`)
- [ ] **Step 3: Dispatch fresh whole-branch code review over `frontend/` changes against `docs/superpowers/specs/2026-12-06-frontend-glass-redesign-design.md` and `project_audit/all_issues_found.md`**
- [ ] **Step 4: Fix any Critical/Important findings via RED→GREEN TDD and re-run all 4 frontend checks (`test`, `typecheck`, `lint`, `build`) cleanly.**
