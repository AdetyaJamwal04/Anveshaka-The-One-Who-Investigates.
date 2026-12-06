# Spatial Obsidian Glass + Editorial Asymmetric UI Plan

> **For agentic workers:** Apply strictly inside `frontend/`. Leave `backend/`, `Dockerfile`, `frontend/apphosting.yaml`, and `frontend/firebase.json` untouched. Keep all `F-01`–`F-20` functional fixes intact.

**Goal:** Combine Concept 1's dark-first **Spatial Obsidian Glass** palette (`#090A0F` obsidian canvas, `#F4F2ED` warm pearl typography, cyan–lavender–amber prism refraction, luminous pearl CTA pills) with Concept 2's **Asymmetrical Editorial Bento** landing composition, cohesive Newsreader serif headings, and pure-calm 4-stage telemetry.

## Assumptions
- Unset first-visit theme defaults to `"dark"` (Obsidian first) while `"system"` continues following OS `prefers-color-scheme` and `"light"` renders a complementary Mineral Quartz Slate palette (`#F3F4F8`, `#0E7490`) rather than Apple blue (`#0071E3`).
- Primary CTA pill buttons use crisp contrast tokens (`--surface-cta` / `--surface-cta-fg`, i.e., luminous pearl `#ECEFF4` with `#090A0F` ink in Obsidian dark mode, `#141722` with `#F8FAFC` ink in Quartz light mode) while `--accent` (`#7DD3FC` dark / `#0E7490` light) powers readable links, icons, and prism highlights.

## File Scope
1. `frontend/app/globals.css` — Update `:root` and `.dark` palette tokens, add `--color-surface-cta` / `--color-surface-cta-hover` / `--color-surface-cta-fg`, enhance `.glass-prism` halo glow, and support `.glass-cta`.
2. `frontend/components/ThemeProvider.tsx` & `frontend/app/layout.tsx` — Default unset theme to `"dark"`, render initial `dark` class on `<html>`, update `viewport.themeColor`, update `selection:bg-accent`.
3. `frontend/components/Navbar.tsx` — Serif brand mark (`Anveshaka`), centered capsule switcher (`Research` | `Library`), pearl-glass `New Research` CTA pill.
4. `frontend/components/PipelineTracker.tsx` — Obsidian smoked-glass step pills, prism-tinted progress fill, high-contrast active/completed icon badges.
5. `frontend/app/page.tsx` — Concept 2's asymmetrical 12-column editorial bento (`lg:col-span-7` featured brief/guidance card + `lg:col-span-5` stacked calm 4-stage flow preview & secondary recent report / library card), Newsreader serif hero headline, prism-ringed search capsule, and 3 sample prompt chips.
6. `frontend/app/research/page.tsx` & `frontend/app/reports/page.tsx` — Align primary CTA buttons with `.glass-cta` and Newsreader serif page headers (`reports/page.tsx`, `research/page.tsx`).
7. `frontend/components/ThemeProvider.test.tsx` & `frontend/app/pages.test.tsx` — Update default Obsidian theme test expectations and verify asymmetrical bento + theme tokens.
8. Verification — Run `npm test -- --watchAll=false`, `npm run typecheck`, `npm run lint`, and `npm run build` inside `frontend/`.
