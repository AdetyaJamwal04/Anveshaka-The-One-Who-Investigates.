# Anveshaka Frontend

Web client for the **Anveshaka** autonomous deep research agent, built with **Next.js 16**, **React 19**, **TypeScript**, and **Tailwind CSS v4**.

## Design & Features

- **Spatial Obsidian Glass & Editorial Asymmetric Layout:** Dark-first obsidian glass canvas (`Newsreader` serif display headings + `Geist` UI typography) with cyan–lavender–amber prism refraction, luminous pearl CTA pills, and a Light Mineral Quartz mode toggle.
- **Floating Capsule Navigation:** Compact frosted navigation capsule (`Anveshaka`, `Research` / `Library` switcher, `Light / System / Dark` toggle, and `New Research` CTA) with responsive mobile drawer.
- **Calm 4-Stage Research Workspace (`/research`):** Real-time SSE progress bar mapped cleanly into plain-English customer phases (`Understanding` → `Searching` → `Verifying` → `Writing`), supporting `: ping` heartbeats and graceful final-round transitions without raw telemetry clutter.
- **Asymmetrical Landing Bento (`/`):** Prism search capsule paired with recent brief cards and a compact workflow preview.
- **Library & Cited Dossier Reader (`/reports`, `/report/[id]`):** Live query filtering, outline Table of Contents (`strict-mode` deterministic heading anchors), clean Markdown `.md` downloads (`?raw=1`), and isolated light-paper PDF export via `ExportPdfButton`.

## Server-Side Proxy Architecture

Browser traffic talks strictly to Next.js Route Handlers under `/api/*`, which inject shared helpers from [lib/backend.ts](lib/backend.ts):
- `GET /api/health` → `BACKEND_URL/health`
- `GET /api/reports` → `BACKEND_URL/reports`
- `GET /api/reports/[filename]` (`?raw=1` optional) → `BACKEND_URL/reports/{filename}`
- `GET /api/research/stream` → `BACKEND_URL/research/stream` (edge per-IP rate limiting + sanitized SSE errors)

When `BACKEND_API_KEY` is configured in the Next.js server environment, every proxy request automatically attaches `X-API-Key` server-side so credentials never reach the browser.

## Quick Start

### 1. Install Dependencies
```bash
npm install
```

### 2. Configure Environment *(Optional locally)*
Create `frontend/.env.local` if pointing to a non-default backend (defaults to `http://127.0.0.1:8000`):
```env
BACKEND_URL=http://127.0.0.1:8000
# Optional unless backend has BACKEND_API_KEY enabled:
# BACKEND_API_KEY=your_shared_secret
```

### 3. Run Development Server
```bash
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

## Verification & Build

```bash
npm test -- --watchAll=false
npm run typecheck
npm run lint
npm run build
```

## Deployment (Firebase App Hosting)

**Live URL:** `https://anveshaka-frontend--anveshaka-app-261211.us-central1.hosted.app` (Project `anveshaka-app-261211`, region `us-central1`).

Configured via `apphosting.yaml`, `.firebaserc`, and `firebase.json`:

1. Configure `runConfig` (`minInstances: 0`, `maxInstances: 1`), `BACKEND_URL`, and Secret Manager `BACKEND_API_KEY` in `apphosting.yaml`:
   ```yaml
   runConfig:
     minInstances: 0
     maxInstances: 1
     concurrency: 80
     cpu: 1
     memoryMiB: 512

   env:
     - variable: BACKEND_URL
       value: https://anveshaka-backend-1037044579329.us-central1.run.app
       availability:
         - RUNTIME
     - variable: BACKEND_API_KEY
       secret: BACKEND_API_KEY
       availability:
         - RUNTIME
   ```

2. Grant App Hosting secret access and deploy:
   ```bash
   firebase apphosting:secrets:grantaccess BACKEND_API_KEY --project=anveshaka-app-261211 --location=us-central1 --backend=anveshaka-frontend
   firebase deploy --only apphosting --project=anveshaka-app-261211
   ```
