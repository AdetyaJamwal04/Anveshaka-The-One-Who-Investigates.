# Anveshaka Frontend Redesign — Design Spec

**Date:** 2026-12-06
**Scope:** Complete customer-facing redesign of `frontend/` (`app/`, `components/`, `lib/`, `globals.css`, `next.config.ts`, `package.json`, `jest.config.*`) resolving all frontend and frontend-tooling findings in `project_audit/all_issues_found.md` (`F-01`–`F-20`, `D-04`, `T-04`, plus proxy security `S-01`/`S-04` and `S-02` client handling). Backend (`backend/`) and deployment files (`Dockerfile`, `apphosting.yaml`, `firebase.json`) remain untouched.

## 1. Intent & Design Philosophy

Transform Anveshaka from an engineering telemetry console into a **calm, Apple-inspired Liquid Glass research product** with **minimum customer-facing telemetry**:
- **Anti-AI-Slop Discipline:** Zero neon purple/cyan dark-mode clichés, zero emoji badges, zero decorative filler cards, zero terminal logs or internal graph IDs (`Node 01..08`, `sq_1`, `Iteration Round 1/3`).
- **Liquid Glass & Prism Tinting:** Translucent frosted surfaces (`backdrop-filter: blur(22px) saturate(180%)`), hairline `1px` specular top luminance, generous rounded bubble geometry (`rounded-full` pills, `rounded-2xl` / `rounded-3xl` cards), and subtle low-opacity prismatic edge refraction (`cyan / soft lavender / warm amber` sheen) reserved strictly for active focus rings and the active research progress capsule.
- **Motion Discipline:** Smooth spring-curve CSS transitions (`cubic-bezier(0.22, 1, 0.36, 1)`), subtle shimmer/breath on the active stage pill, and full `@media (prefers-reduced-motion: reduce)` support.
- **Pure Calm Progress (Option 1):** During live research, show a single rounded glass progress capsule with 4 plain-English phases (`Understanding` → `Searching` → `Verifying` → `Writing`), a concise status line, and subtle source count — no `Execution Log`, no `Decomposed Facets`, and no query/round counters.

## 2. Information Architecture & Pages

1. **Global Navigation (`components/Navbar.tsx`):**
   - Floating frosted-glass capsule header (`<span>` wordmark `Anveshaka`, never duplicate `<h1>`).
   - Two primary links (`Research`, `Library`), accessible theme toggle (`ThemeToggle`), primary pill CTA (`New Research`), and responsive mobile navigation below `md`.
   - Removes `"// 01"`, `"Active Expeditions"`, `"Primary Dossiers"`, and dead `"Provenance"` span.
2. **Landing Page (`app/page.tsx`):**
   - Centered editorial hero with frosted pill badge (`अन्वेषक · Research Assistant`), refined serif/sans headline, and a pill-shaped glass search bubble (`5..1000` char validation) with 3 clickable topic pills.
   - 3 concise capability bubbles (*Multi-source synthesis*, *Cross-checked claims*, *Cited reading*).
   - Optional *"Recent Reports"* strip (up to 3 glass cards with accurate `"View all"` link and `AbortController` fetch guard).
3. **Live Research Console (`app/research/page.tsx`):**
   - Pill search bar (`5..1000` chars) + `"Stop"` pill button during active SSE runs + automatic `EventSource` cleanup on unmount/reset/new run.
   - Single calm glass progress capsule (`components/PipelineTracker.tsx`) mapping backend SSE stages (`Synthesize`/`Decompose` → `Understanding`, `Search` → `Searching`, `Extract`/`Reflect` → `Verifying`, `Report` → `Writing`) with smooth progress fill and zero internal telemetry.
   - Smooth transition to rendered report card (`prose-ledger report-content`), concise toolbar (`Copy`, `Download .md`, `Export PDF`, `Open in Library` when `dossier_id` arrives, `New Research` full reset), and clear error handling including empty-report `END` events.
   - Delete unused `LiveActivity.tsx` and `ResearchFacets.tsx`.
4. **Library Archive (`app/reports/page.tsx`):**
   - Frosted search pill filtering across `query`, formatted title, and `filename`.
   - Grid of rounded glass dossier cards displaying ISO/epoch-safe formatted dates (`F-03`), size, source/read-time pills, `"Read"` link, and raw `.md` download via `/api/reports/[filename]?raw=1` (`F-02`).
   - Real error recovery card when backend is unreachable (`F-06`).
5. **Dossier Reader (`app/report/[id]/page.tsx`):**
   - Editorial frosted paper-glass article container (`prose-ledger report-content`), metadata header using `ReportDetail` fields when available, working sticky `Outline` ToC with deterministic heading `id`s via `ReactMarkdown` custom heading components (skipping fenced code blocks, `F-07`), `AbortController` fetch cleanup, no double `decodeURIComponent` (`F-16`), and non-blocking `ExportPdfButton` (`F-15`).

## 3. Proxy, Theme & Testing Contracts

- **API Proxies (`app/api/**`):** `cache: "no-store"`, `AbortSignal.timeout(10000)`, accurate HTTP error status propagation (`502`/`503`/`404`/`400`), path-traversal validation (`^[a-zA-Z0-9._-]+$`) + `?raw=1` markdown response in `reports/[filename]/route.ts`, and sanitized error messages in `research/stream/route.ts`.
- **Theme (`ThemeProvider.tsx`, `globals.css`):** Fix `resolvedTheme` `"system"` fallback to `"light"`, eliminate hydration mismatch via `mounted` gating, define all Tailwind v4 tokens (`surface-secondary`, `amber`, `amber-subtle`, glass/prism tokens), and style all markdown + `@media print` elements.
- **Recursive Verification (`T-04`, `D-04`):** Add `"test": "jest"` and `"typecheck": "tsc --noEmit"` to `package.json`; convert `jest.config.js` to `jest.config.mjs` (ESLint clean); remove unused `msw`/`ts-node`/`@playwright/test` and broken `playwright.config.ts`; add comprehensive Jest + RTL test suites covering utilities, `lib/api.ts`, all 4 API proxy routes, `ThemeProvider`, `Navbar`, `PipelineTracker`, `ExportPdfButton`, and all 4 pages.
