"""
FastAPI server exposing the Anveshaka pipeline as REST endpoints.

Provides a blocking POST endpoint for full research runs,
a Server-Sent Events (SSE) streaming endpoint for real-time progress,
and report management endpoints for the frontend.
"""

import os
import sys

# Ensure backend directory is in sys.path for local module resolution
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import asyncio
import contextlib
import glob
import hmac
import json
import time
from collections import deque
from datetime import datetime
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

import config
from graph import _get_max_rounds, app as research_graph
from storage import (
    get_default_reports_dir,
    get_dossier_store,
    safe_resolve_under,
    validate_dossier_id,
)


def _is_strict_auth_mode() -> bool:
    return (
        bool(os.getenv("K_SERVICE"))
        or os.getenv("ENVIRONMENT", "").lower() == "production"
        or os.getenv("REQUIRE_BACKEND_AUTH", "").lower() in ("1", "true", "yes")
    )


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except ValueError:
        return default


_docs_enabled = (not _is_strict_auth_mode()) or os.getenv("ENABLE_API_DOCS", "").lower() in (
    "1",
    "true",
    "yes",
)

app = FastAPI(
    title="Anveshaka API",
    description="Autonomous Research Agent powered by LangGraph — अन्वेषक",
    version="1.0.0",
    docs_url="/docs" if _docs_enabled else None,
    redoc_url="/redoc" if _docs_enabled else None,
    openapi_url="/openapi.json" if _docs_enabled else None,
)

# ── CORS & Security Headers ──────────────────────────────────────
_DEFAULT_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"
_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", _DEFAULT_ORIGINS).split(",")
    if origin.strip() and origin.strip() != "*"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-API-Key"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith(("/reports", "/research")):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


# ── Auth, Rate Limiting & Concurrency Guards ─────────────────────
class _SlidingWindowRateLimiter:
    """Bounded per-key in-memory sliding-window limiter."""

    def __init__(self, max_keys: int = 4096) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._max_keys = max_keys

    def clear(self) -> None:
        self._hits.clear()

    def check(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        if key not in self._hits and len(self._hits) >= self._max_keys:
            stale = [k for k, dq in self._hits.items() if not dq or dq[-1] <= cutoff]
            for k in stale:
                del self._hits[k]
            if len(self._hits) >= self._max_keys:
                oldest = next(iter(self._hits))
                del self._hits[oldest]

        dq = self._hits.setdefault(key, deque())
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, int(window_seconds - (now - dq[0])) + 1)
            return False, retry_after
        dq.append(now)
        return True, 0


_rate_limiter = _SlidingWindowRateLimiter()
_active_research_count = 0


def _client_ip(request: Request) -> str:
    trust_proxy = _is_strict_auth_mode() or os.getenv("TRUST_PROXY_HEADERS", "").lower() in (
        "1",
        "true",
        "yes",
    )
    if trust_proxy:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


def require_api_auth(request: Request) -> None:
    expected = os.getenv("BACKEND_API_KEY", "").strip()
    if not expected:
        if _is_strict_auth_mode():
            raise HTTPException(status_code=503, detail="API authentication is not configured.")
        return

    candidate = request.headers.get("x-api-key", "").strip()
    if not candidate:
        auth_header = request.headers.get("authorization", "").strip()
        if auth_header.lower().startswith("bearer "):
            candidate = auth_header[7:].strip()

    if not candidate or not hmac.compare_digest(candidate, expected):
        raise HTTPException(status_code=401, detail="Unauthorized.")


def _enforce_rate_limit(request: Request, bucket: str, limit_env: str, default_limit: int) -> None:
    limit = _env_int(limit_env, default_limit)
    window = _env_int("RATE_LIMIT_WINDOW_SECONDS", 60)
    allowed, retry_after = _rate_limiter.check(
        f"{bucket}:{_client_ip(request)}",
        limit=limit,
        window_seconds=window,
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please slow down.",
            headers={"Retry-After": str(retry_after)},
        )


def require_research_rate_limit(request: Request) -> None:
    _enforce_rate_limit(request, "research", "RESEARCH_RATE_LIMIT", 10)


def require_reports_rate_limit(request: Request) -> None:
    _enforce_rate_limit(request, "reports", "REPORTS_RATE_LIMIT", 60)


def _acquire_research_slot() -> None:
    global _active_research_count
    max_concurrent = _env_int("MAX_CONCURRENT_RESEARCH", 4)
    if _active_research_count >= max_concurrent:
        raise HTTPException(
            status_code=429,
            detail="Research capacity busy. Please try again shortly.",
            headers={"Retry-After": "15"},
        )
    _active_research_count += 1


def _release_research_slot() -> None:
    global _active_research_count
    if _active_research_count > 0:
        _active_research_count -= 1


# ── Global Exception Handler ────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    print(f"[API] Unhandled error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal error occurred. Please try again."},
    )


# ── Schemas ──────────────────────────────────────────────────────
class ResearchRequest(BaseModel):
    query: str = Field(..., min_length=5, max_length=1000)


class ResearchResponse(BaseModel):
    query: str
    report: str
    dossier_id: str = ""


class ReportSummary(BaseModel):
    filename: str
    path: str = ""
    size_bytes: int = 0
    modified: str
    query: str = ""
    intent: str = "research"
    sources_count: int = 0
    claims_count: int = 0
    read_time_minutes: int = 1


# ── Health & Info Endpoints ─────────────────────────────────────
@app.get("/")
async def root():
    return {
        "name": "Anveshaka API",
        "tagline": "अन्वेषक — Autonomous Research Agent",
        "version": "1.0.0",
        "status": "online",
        "docs": "/docs",
    }


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/health/live")
async def liveness():
    return {"status": "alive", "timestamp": datetime.now().isoformat()}


@app.get("/health/ready")
async def readiness():
    has_gemini = bool(os.getenv("GEMINI_API_KEY") or config.GEMINI_API_KEY)
    has_tavily = bool(os.getenv("TAVILY_API_KEY") or config.TAVILY_API_KEY)
    checks = {
        "llm": "configured" if (has_gemini and has_tavily) else "missing_api_keys",
        "storage": "ready",
    }
    try:
        store = get_dossier_store()
        await store.list_dossier_summaries(limit=1)
    except Exception as e:
        print(f"[API] Readiness storage check failed: {e}")
        checks["storage"] = "error"
        return JSONResponse(status_code=503, content={"status": "degraded", "checks": checks})

    if not (has_gemini and has_tavily):
        return JSONResponse(status_code=503, content={"status": "degraded", "checks": checks})
    return {"status": "ready", "checks": checks}


# ── POST /research (blocking) ───────────────────────────────────
REQUEST_TIMEOUT = 180.0  # 3 minute hard limit


@app.post(
    "/research",
    response_model=ResearchResponse,
    dependencies=[Depends(require_api_auth), Depends(require_research_rate_limit)],
)
async def run_research(request: ResearchRequest):
    print(f"\n[API] Received research request: '{request.query}'")
    _acquire_research_slot()

    try:
        final_state = await asyncio.wait_for(
            research_graph.ainvoke({"query": request.query}),
            timeout=REQUEST_TIMEOUT,
        )

        report_content = final_state.get("report_markdown")
        if not report_content:
            raise HTTPException(status_code=500, detail="Research completed but no report was generated.")

        return ResearchResponse(
            query=request.query,
            report=report_content,
            dossier_id=str(final_state.get("dossier_id") or ""),
        )
    except asyncio.TimeoutError:
        print(f"[API] Research timed out after {REQUEST_TIMEOUT}s")
        raise HTTPException(status_code=504, detail="Research timed out. Try a simpler query.")
    except HTTPException:
        raise
    except Exception as e:
        print(f"[API] Research execution failed: {e}")
        raise HTTPException(status_code=500, detail="Research execution failed. Please try again.")
    finally:
        _release_research_slot()


# ── GET /research/stream (SSE) ──────────────────────────────────
NODE_DISPLAY_NAMES = {
    "synthesize": "Synthesize",
    "decompose": "Decompose",
    "generate_queries": "Search",
    "execute_searches": "Search",
    "extract_claims": "Extract",
    "reflect": "Reflect",
    "report": "Report",
}


async def research_event_generator(query: str):
    """
    Generator that yields Server-Sent Events (SSE) as LangGraph nodes finish.
    Sends enriched payloads including sub-questions, stats, and the final report.
    Emits periodic ping heartbeats every 3s to prevent proxy/browser stream timeouts.
    """
    queue: asyncio.Queue = asyncio.Queue()
    done = asyncio.Event()

    async def _run_stream():
        final_payload = None
        async for event in research_graph.astream({"query": query}, stream_mode="updates"):
            for node_name, state_update in event.items():
                stage = NODE_DISPLAY_NAMES.get(node_name, node_name)
                payload = {
                    "node": node_name,
                    "stage": stage,
                    "status": "completed",
                }

                if isinstance(state_update, dict):
                    if "sub_questions" in state_update:
                        sqs = state_update["sub_questions"]
                        payload["sub_questions"] = [
                            {
                                "id": sq.id,
                                "text": sq.text,
                                "priority": sq.priority,
                                "parent_intent": getattr(sq, "parent_intent", ""),
                            }
                            for sq in sqs
                        ]

                    if "search_queries" in state_update:
                        payload["query_count"] = len(state_update["search_queries"])

                    if "search_results" in state_update:
                        payload["result_count"] = len(state_update["search_results"])

                    if "store" in state_update:
                        store = state_update["store"]
                        payload["evidence_count"] = len(store.evidence)
                        payload["source_count"] = len(set(e.source_url for e in store.evidence))

                    if "round_num" in state_update:
                        payload["round_num"] = state_update["round_num"]

                    if "verdicts" in state_update:
                        verdicts = state_update["verdicts"]
                        verdict_items = [
                            {"sub_question_id": v.sub_question_id, "verdict": v.verdict}
                            for v in verdicts
                        ]
                        payload["verdicts"] = verdict_items
                        if node_name == "reflect":
                            any_needs_more = any(v["verdict"] == "needs_more" for v in verdict_items)
                            next_round = payload.get("round_num")
                            within_budget = next_round is None or int(next_round) <= _get_max_rounds()
                            payload["will_continue"] = bool(any_needs_more and within_budget)

                    if "report_markdown" in state_update:
                        final_payload = {
                            "node": "END",
                            "stage": "Complete",
                            "status": "completed",
                            "report": str(state_update["report_markdown"]),
                            "dossier_id": str(state_update.get("dossier_id") or ""),
                        }

                await queue.put(f"data: {json.dumps(payload)}\n\n")

        if final_payload is not None:
            await queue.put(f"data: {json.dumps(final_payload)}\n\n")

    async def execute_graph():
        try:
            await asyncio.wait_for(_run_stream(), timeout=REQUEST_TIMEOUT)
        except asyncio.TimeoutError:
            print(f"[API] SSE research timed out after {REQUEST_TIMEOUT}s")
            await queue.put(f"data: {json.dumps({'error': 'Research timed out. Try a simpler query.'})}\n\n")
        except Exception as e:
            print(f"[API] SSE stream error: {e}")
            await queue.put(f"data: {json.dumps({'error': 'An internal error occurred during research.'})}\n\n")
        finally:
            done.set()

    task = asyncio.create_task(execute_graph())

    try:
        while not done.is_set() or not queue.empty():
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=3.0)
                yield msg
            except asyncio.TimeoutError:
                yield ": ping\n\n"
    finally:
        if not task.done():
            task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        _release_research_slot()


@app.get(
    "/research/stream",
    dependencies=[Depends(require_api_auth), Depends(require_research_rate_limit)],
)
async def stream_research(query: str = Query(..., min_length=5, max_length=1000)):
    """
    Server-Sent Events endpoint. Streams progress updates to the client
    in real-time as the LangGraph executes.
    """
    _acquire_research_slot()
    return StreamingResponse(
        research_event_generator(query),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ── Report Management ───────────────────────────────────────────
REPORTS_DIR = get_default_reports_dir()
os.makedirs(REPORTS_DIR, exist_ok=True)


def _scan_loose_reports(reports_dir: str, seen_ids: set[str]) -> list[ReportSummary]:
    if not os.path.isdir(reports_dir):
        return []
    loose: list[ReportSummary] = []
    for filepath in sorted(glob.glob(os.path.join(reports_dir, "*.md")), reverse=True):
        fname = os.path.basename(filepath)
        if fname not in seen_ids:
            stat = os.stat(filepath)
            loose.append(
                ReportSummary(
                    filename=fname,
                    path=fname,
                    size_bytes=stat.st_size,
                    modified=datetime.fromtimestamp(stat.st_mtime).isoformat(),
                )
            )
    return loose


@app.get(
    "/reports",
    dependencies=[Depends(require_api_auth), Depends(require_reports_rate_limit)],
)
async def list_reports():
    """List all saved research dossiers from persistent storage."""
    summaries: list[ReportSummary] = []
    seen_ids: set[str] = set()

    try:
        store = get_dossier_store()
        records = await store.list_dossier_summaries(limit=100)
        for r in records:
            fname = f"{r['id']}.md"
            seen_ids.add(r["id"])
            seen_ids.add(fname)
            summaries.append(
                ReportSummary(
                    filename=fname,
                    path=fname,
                    size_bytes=r["size_bytes"],
                    modified=r["created_at"],
                    query=r["query"],
                    intent=r["intent"],
                    sources_count=r["sources_count"],
                    claims_count=r["claims_count"],
                    read_time_minutes=r["read_time_minutes"],
                )
            )
    except Exception as e:
        print(f"[API] Error querying dossier store: {e}")

    summaries.extend(await asyncio.to_thread(_scan_loose_reports, REPORTS_DIR, seen_ids))
    summaries.sort(key=_summary_modified_key, reverse=True)
    return summaries


def _summary_modified_key(summary: ReportSummary) -> float:
    try:
        return datetime.fromisoformat(summary.modified.replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0.0


@app.get(
    "/reports/{filename}",
    dependencies=[Depends(require_api_auth), Depends(require_reports_rate_limit)],
)
async def get_report(filename: str):
    """Retrieve a specific saved dossier by ID or filename."""
    try:
        clean_id = validate_dossier_id(filename)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid report identifier.")

    try:
        store = get_dossier_store()
        record = await store.get_dossier(clean_id)
        if record:
            return {
                "filename": f"{record.id}.md",
                "id": record.id,
                "query": record.query,
                "content": record.report_markdown,
                "created_at": record.created_at,
                "read_time_minutes": record.read_time_minutes,
                "sources_count": record.sources_count,
                "claims_count": record.claims_count,
            }
    except Exception as e:
        print(f"[API] Error retrieving dossier from store: {e}")

    try:
        filepath = safe_resolve_under(REPORTS_DIR, f"{clean_id}.md")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid report identifier.")

    if await asyncio.to_thread(filepath.is_file):
        content = await asyncio.to_thread(filepath.read_text, encoding="utf-8")
        return {"filename": filepath.name, "content": content}

    raise HTTPException(status_code=404, detail="Dossier not found.")


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("api:app", host="0.0.0.0", port=port, reload=True)
