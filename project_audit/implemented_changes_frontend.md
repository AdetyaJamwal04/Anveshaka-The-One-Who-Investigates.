# Anveshaka — Frontend Redesign Execution Ledger (`project_audit/implemented_changes_frontend.md`)

**Plan:** `docs/superpowers/plans/2026-12-06-frontend-glass-redesign.md`
**Spec:** `docs/superpowers/specs/2026-12-06-frontend-glass-redesign-design.md`
**Audit Contract:** `project_audit/all_issues_found.md` (`F-01`–`F-20`, `D-04`, `T-04`, `S-01`/`S-04` proxy items)
**Scope Boundary:** `backend/`, `Dockerfile`, `frontend/apphosting.yaml`, and `frontend/firebase.json` remain untouched.

## Pre-Flight Interface Rulings

1. **Task 1 (`frontend/lib/format.ts`, `frontend/lib/api.ts`) -> Tasks 2, 4, 5:**
   - `formatReportTitle(filename: string): string`, `formatReportDate(timestampStr: string): string`, `slugifyHeading(text: string): string`, `extractMarkdownHeadings(markdown: string): HeadingEntry[]`.
   - Ruling: `streamResearch` invokes `onError` on repeated/malformed SSE JSON parse errors (threshold: 1 parse failure invokes `onError` and closes cleanly rather than leaving silent broken state).
   - Ruling: `app/api/routes.test.ts` uses `/** @jest-environment node */` so native Node `Request`/`Response`/`ReadableStream`/`AbortSignal.timeout` run cleanly without jsdom polyfills.
2. **Task 3 (`globals.css`, `ThemeProvider.tsx`) -> Tasks 4, 5:**
   - `ThemeProvider` initializes `theme` as `"system"` during SSR + first client render and reads `localStorage` inside `useEffect` (`mounted` flag) to guarantee zero React hydration mismatches; `resolvedTheme` resolves `"light"` when OS prefers light.
3. **Task 4 (`PipelineTracker.tsx`, `Navbar.tsx`, `ExportPdfButton.tsx`) -> Task 5:**
   - Option 1 pure-calm `PipelineTracker` renders 4 stages (`"Understanding" | "Searching" | "Verifying" | "Writing"`), `statusText?: string`, and `sourceCount?: number`.
   - Ruling: Delete `LiveActivity.tsx` and `ResearchFacets.tsx` (0 callers under Option 1 pure-calm telemetry) and delete broken `playwright.config.ts` (`./e2e` does not exist; recursive Jest/RTL + `tsc` + `eslint` + `next build` provide verification).
   - Ruling: Keep `ThemeToggle.tsx` as the compact 3-way glass pill (`Light` / `System` / `Dark`) mounted inside `Navbar.tsx`.

---

## Execution Log

*(Appended after each task passes TDD RED→GREEN and targeted checks.)*

### Task 1: Tooling Hygiene, Shared Formatters & API Client
- **Addressed:** `D-04`, `F-03`, `F-07` (slug), `F-16` (format), `F-18`, `F-20`
- **Modified:** [package.json](file:///c:/Projects/Anveshaka/frontend/package.json), [jest.config.mjs](file:///c:/Projects/Anveshaka/frontend/jest.config.mjs), [next.config.ts](file:///c:/Projects/Anveshaka/frontend/next.config.ts), [format.ts](file:///c:/Projects/Anveshaka/frontend/lib/format.ts), [api.ts](file:///c:/Projects/Anveshaka/frontend/lib/api.ts), [format.test.ts](file:///c:/Projects/Anveshaka/frontend/lib/format.test.ts), [api.test.ts](file:///c:/Projects/Anveshaka/frontend/lib/api.test.ts) (deleted `jest.config.js`, `playwright.config.ts`)
- **Root-cause fixes:** Added `"test"` and `"typecheck"` scripts; removed unused `msw`/`ts-node`/`@playwright/test`; switched Jest config to ESM; removed hardcoded dev LAN IPs from `next.config.ts`; created shared `formatReportTitle`, `formatReportDate` (ISO + epoch), `slugifyHeading`, and `extractMarkdownHeadings` (fenced-code aware); hardened `listReports` array validation and `streamResearch` malformed-JSON error handling.
- **Verification:** `npm test -- --watchAll=false lib/format.test.ts lib/api.test.ts` -> `2 suites, 9 passed in 2.313 s`.

### Task 2: Hardened Next.js API Proxy Routes
- **Addressed:** `S-01` (proxy), `S-04`, `F-02`, `F-06`, `F-12`, `F-14`
- **Modified:** [health/route.ts](file:///c:/Projects/Anveshaka/frontend/app/api/health/route.ts), [reports/route.ts](file:///c:/Projects/Anveshaka/frontend/app/api/reports/route.ts), [reports/[filename]/route.ts](file:///c:/Projects/Anveshaka/frontend/app/api/reports/%5Bfilename%5D/route.ts), [research/stream/route.ts](file:///c:/Projects/Anveshaka/frontend/app/api/research/stream/route.ts), [routes.test.ts](file:///c:/Projects/Anveshaka/frontend/app/api/routes.test.ts)
- **Root-cause fixes:** Added `cache: "no-store"` and `AbortSignal.timeout(10000)` to proxy fetches; prevented `/api/reports` from swallowing upstream errors as `200 []`; added `^[a-zA-Z0-9._-]+$` validation + `..` rejection (`400`), `?raw=1` `text/markdown` attachment response, and `404` vs `502` differentiation in `/api/reports/[filename]`; enforced `5..1000` query bounds and sanitized upstream SSE error messages in `/api/research/stream`.
- **Verification:** `npm test -- --watchAll=false app/api/routes.test.ts` -> `1 suite, 7 passed in 0.899 s`.

### Task 3: Liquid Glass Design System, Typography & ThemeProvider Fix
- **Addressed:** `F-01`, `F-08`, `F-09`
- **Modified:** [globals.css](file:///c:/Projects/Anveshaka/frontend/app/globals.css), [layout.tsx](file:///c:/Projects/Anveshaka/frontend/app/layout.tsx), [ThemeProvider.tsx](file:///c:/Projects/Anveshaka/frontend/components/ThemeProvider.tsx), [ThemeProvider.test.tsx](file:///c:/Projects/Anveshaka/frontend/components/ThemeProvider.test.tsx)
- **Root-cause fixes:** Replaced `ThemeProvider` `resolvedTheme` `"dark" : "dark"` bug and synchronous `localStorage` initial state with `useSyncExternalStore` (fixing light OS system mode + eliminating hydration mismatch); defined missing `surface-secondary`, `amber`, and `amber-subtle` tokens plus Liquid Glass / prism-edge / spring-motion utilities (`prefers-reduced-motion` safe) and complete `.prose-ledger` / `.report-content` / `@media print` typography in `globals.css`.
- **Verification:** `npm test -- --watchAll=false components/ThemeProvider.test.tsx` -> `1 suite, 3 passed in 1.691 s`.

### Task 4: Floating Glass Chrome, Pure-Calm Progress Pill & PDF Export
- **Addressed:** `F-08`, `F-13`, `F-14`, `F-15`, `F-17`, `F-20`
- **Modified:** [types.ts](file:///c:/Projects/Anveshaka/frontend/lib/types.ts), [ThemeToggle.tsx](file:///c:/Projects/Anveshaka/frontend/components/ThemeToggle.tsx), [Navbar.tsx](file:///c:/Projects/Anveshaka/frontend/components/Navbar.tsx), [PipelineTracker.tsx](file:///c:/Projects/Anveshaka/frontend/components/PipelineTracker.tsx), [ExportPdfButton.tsx](file:///c:/Projects/Anveshaka/frontend/components/ExportPdfButton.tsx), [Navbar.test.tsx](file:///c:/Projects/Anveshaka/frontend/components/Navbar.test.tsx), [PipelineTracker.test.tsx](file:///c:/Projects/Anveshaka/frontend/components/PipelineTracker.test.tsx), [ExportPdfButton.test.tsx](file:///c:/Projects/Anveshaka/frontend/components/ExportPdfButton.test.tsx) (deleted `LiveActivity.tsx`, `ResearchFacets.tsx`)
- **Root-cause fixes:** Replaced `<h1>` brand + `// 01` + `Provenance` in `Navbar` with floating frosted capsule header, mobile drawer, and hydration-safe `ThemeToggle`; redesigned `PipelineTracker` into 4 plain-English Apple glass phases (`Understanding`, `Searching`, `Verifying`, `Writing`) with responsive grid and zero internal telemetry; fixed `ExportPdfButton` pagination (`["css", "legacy"]`), non-ASCII filename fallback (`"report"`), light CSS variable isolation, and inline `role="alert"` replacing `window.alert()`.
- **Verification:** `npm test -- --watchAll=false components/Navbar.test.tsx components/PipelineTracker.test.tsx components/ExportPdfButton.test.tsx` -> `3 suites, 4 passed in 2.793 s`.

### Task 5: Pages Redesign & Cross-Layer Contract Fixes
- **Addressed:** `F-01`–`F-07`, `F-10`–`F-12`, `F-16`, `F-18`, `F-19`, `T-04`
- **Modified:** [page.tsx](file:///c:/Projects/Anveshaka/frontend/app/page.tsx), [research/page.tsx](file:///c:/Projects/Anveshaka/frontend/app/research/page.tsx), [reports/page.tsx](file:///c:/Projects/Anveshaka/frontend/app/reports/page.tsx), [report/[id]/page.tsx](file:///c:/Projects/Anveshaka/frontend/app/report/%5Bid%5D/page.tsx), [jest.config.mjs](file:///c:/Projects/Anveshaka/frontend/jest.config.mjs), [pages.test.tsx](file:///c:/Projects/Anveshaka/frontend/app/pages.test.tsx)
- **Root-cause fixes:** Redesigned all 4 pages with Apple-inspired Liquid Glass bubbles, pill inputs/toolbars, single `<h1>` semantics, and Option 1 pure-calm telemetry; enforced `5..1000` char validation; mapped SSE stages cleanly (`generate_queries` keeps `Searching` active, `reflect` loops on `needs_more`, `END` handles empty reports as errors and exposes `Open in Library` via `dossier_id`); added unmount/`New Research`/`Stop` SSE cleanup and `AbortController`/cancellation guards; formatted ISO & epoch dates via `formatReportDate`; enabled query search and `?raw=1` raw Markdown download in `/reports`; added custom `ReactMarkdown` heading ID renderers matching Outline anchors and removed double `decodeURIComponent` in `/report/[id]`.
- **Verification:** `npm test -- --watchAll=false app/pages.test.tsx` -> `1 suite, 5 passed in 2.197 s`.

---

## Whole-Branch Code Review & Fix Pass

- **Reviewer assessment (pre-fix):** `0` Critical, `1` Important, `3` Minor.
- **Important Fix Applied (RED→GREEN TDD):**
  - `Final: fixed Important #1 (Outline ToC heading ID drift on re-render & React StrictMode)` — Replaced mutable closure `Map` inside `useMemo(..., [])` in [report/[id]/page.tsx](file:///c:/Projects/Anveshaka/frontend/app/report/%5Bid%5D/page.tsx) with stateless `mapHeadingLinesToIds` (`scanMarkdownHeadings` in [format.ts](file:///c:/Projects/Anveshaka/frontend/lib/format.ts)) keyed by AST `node.position.start.line` (with `slugifyHeading` fallback), verified by `StrictMode` + click re-render test in [pages.test.tsx](file:///c:/Projects/Anveshaka/frontend/app/pages.test.tsx) RED→GREEN, suite `28/28`.
- **Reviewer Declined-to-Judge Rulings:**
  - `Final: Ruling: Backend and deployment files (Dockerfile, apphosting.yaml, firebase.json) left untouched during frontend redesign — per scope boundary — backend suite verified separately at 96/96.`
  - `Final: Ruling: Live browser visual inspection (rendered backdrop-filter blur, html2pdf canvas rasterization, and live FastAPI SSE stream) not executed in this terminal/Jest run — verified via Next.js production build, CSS token contract tests, and mocked Jest/RTL suites.`
- **Deferred Minors:**
  - `Final: minor (deferred): reflect SSE handler steps to Searching on needs_more even on final MAX_ROUNDS iteration without backend next-stage metadata (frontend/app/research/page.tsx:133-143)`
  - `Final: minor (deferred): Wire AbortSignal through listReports/getReport instead of boolean active guards on mount/refresh (frontend/app/page.tsx, frontend/app/reports/page.tsx, frontend/app/report/[id]/page.tsx)`
  - `Final: minor (deferred): Heading trailing-# strip edge case on ## C# (frontend/lib/format.ts), untrimmed searchQuery filter (frontend/app/reports/page.tsx), pre > code PDF selector (frontend/components/ExportPdfButton.tsx), and "." rejection in frontend/app/api/reports/[filename]/route.ts (rejected 400 by backend)`

## Final Recursive Verification Snapshot

- `npm test -- --watchAll=false` (in `frontend/`) -> **`8 suites passed, 28 tests passed`** (`0` failures, `0` skipped)
- `npm run typecheck` (`tsc --noEmit`) -> **`0` errors** (exit `0`)
- `npm run lint` (`eslint`) -> **`0` errors, `0` warnings** (exit `0`)
- `npm run build` (`next build`) -> **Compiled & built all 8 routes** (exit `0`)
- Backend regression (`pytest -v`) -> **`96 passed`** (`0` failures, `0` skipped)
- No `git commit` executed.

---

## Follow-Up Obsidian Asymmetric UI, Proxy Hardening & Polish Pass (Merged & Updated)

- **Obsidian Asymmetric Redesign:** Switched to dark-first Spatial Obsidian Glass + Editorial Asymmetric bento layout (`app/page.tsx`, `globals.css`, `ThemeProvider.tsx`, `Navbar.tsx`, `PipelineTracker.tsx`, `research/page.tsx`, `reports/page.tsx`, `layout.tsx`), verified live at `http://localhost:3099` (`0` overflow, `0` uncaught console errors).
- **Proxy Hardening & Security Headers:** Centralized server-side `X-API-Key` forwarding and edge stream rate limiting in `frontend/lib/backend.ts`, rejected bare `.` report IDs, restricted `apphosting.yaml` `BACKEND_URL` to `RUNTIME`, and added security headers in `next.config.ts`.
- **Deferred Minor Items Resolved:** Wired `AbortSignal` into `listReports` / `getReport` across pages, handled `will_continue` cleanly on final-round `reflect`, trimmed library search queries, fixed CommonMark `## C#` heading parsing (`lib/format.ts`), and scoped `pre > code` PDF styles (`ExportPdfButton.tsx`).
- **Updated Verification Snapshot:** `npm test -- --watchAll=false` -> **`8 suites, 31 tests passed`**; `tsc --noEmit` -> **`0` errors**; `eslint` -> **`0` errors, 0 warnings**; `npm run build` -> exit **`0`**.

---

## Live Firebase App Hosting Deployment & E2E Pass (`anveshaka-app-261211`)

- **Local Full-Stack E2E Browser Verification:** Verified `/` (`Recent Briefings`), `/reports`, and `/report/[id]` (`Algorithmic trading and equity market liquidity` + Outline) against authenticated local backend (`BACKEND_API_KEY`), with zero failed `/api/*` requests and zero console errors.
- **Firebase App Hosting Rollout (`frontend/apphosting.yaml`, `frontend/.firebaserc`):** Bound `BACKEND_URL` (`https://anveshaka-backend-1037044579329.us-central1.run.app`), Secret Manager `BACKEND_API_KEY` (`apphosting:secrets:grantaccess`), `minInstances: 0`, and `maxInstances: 1`; deployed live at `https://anveshaka-frontend--anveshaka-app-261211.us-central1.hosted.app` (`GET /` -> `200`, `GET /api/health` -> `200`, `GET /api/reports` -> `200 []`, security headers `nosniff`/`DENY`).
