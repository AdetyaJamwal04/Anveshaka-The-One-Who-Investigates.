import asyncio
import json
from datetime import datetime
import pytest
from fastapi.testclient import TestClient
import api
import config
from storage import SQLiteDossierStore
from schemas.schema import ResearchRecord


@pytest.fixture(autouse=True)
def isolated_api_store(tmp_path, monkeypatch):
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()
    store = SQLiteDossierStore(storage_dir=str(reports_dir))
    monkeypatch.setattr(api, "REPORTS_DIR", str(reports_dir))
    monkeypatch.setattr(api, "get_dossier_store", lambda: store)
    api._rate_limiter.clear()
    monkeypatch.setattr(api, "_active_research_count", 0)
    monkeypatch.delenv("BACKEND_API_KEY", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.delenv("REQUIRE_BACKEND_AUTH", raising=False)
    return store, reports_dir


@pytest.fixture
def client():
    return TestClient(api.app)


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_liveness(client):
    response = client.get("/health/live")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "alive"
    assert "timestamp" in data


def test_readiness_returns_503_when_keys_missing(client, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "TAVILY_API_KEY", "")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    response = client.get("/health/ready")
    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "degraded"
    assert data["checks"]["llm"] != "configured"


def test_readiness_returns_200_when_configured(client, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-gemini")
    monkeypatch.setattr(config, "TAVILY_API_KEY", "test-tavily")
    response = client.get("/health/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["checks"]["storage"] == "ready"
    assert data["checks"]["llm"] == "configured"


def test_cors_blocks_arbitrary_origin_by_default(client):
    response = client.get("/health", headers={"Origin": "https://evil.example"})
    assert response.headers.get("access-control-allow-origin") != "*"
    assert "access-control-allow-origin" not in response.headers


def test_get_report_rejects_path_traversal(client):
    for bad in ("..%5CREADME.md", "foo..bar", "bad name"):
        resp = client.get(f"/reports/{bad}")
        assert resp.status_code == 400
    slash_resp = client.get("/reports/..%2FREADME.md")
    assert slash_resp.status_code in (400, 404)
    assert "Anveshaka" not in slash_resp.text


@pytest.mark.anyio
async def test_list_reports_uses_iso_dates_for_db_and_disk_files(client, isolated_api_store):
    store, reports_dir = isolated_api_store
    await store.save_dossier(
        ResearchRecord(
            id="db_dossier_1",
            query="Quantum ties",
            report_markdown="# DB Report",
            created_at="2026-12-05T10:00:00",
        )
    )
    loose_path = reports_dir / "loose_disk_report.md"
    loose_path.write_text("# Disk Report", encoding="utf-8")

    response = client.get("/reports")
    assert response.status_code == 200
    items = response.json()
    assert len(items) == 2
    for item in items:
        parsed = datetime.fromisoformat(item["modified"])
        assert parsed.year >= 2020
        assert "\\" not in item["path"]
        assert "/" not in item["path"]

    detail = client.get("/reports/loose_disk_report.md")
    assert detail.status_code == 200
    assert detail.json()["content"] == "# Disk Report"


def test_post_research_returns_dossier_id_and_sanitizes_errors(client, monkeypatch):
    async def fake_ainvoke(_payload):
        return {"report_markdown": "# Final", "dossier_id": "topic_20261205"}

    monkeypatch.setattr(api.research_graph, "ainvoke", fake_ainvoke)
    resp = client.post("/research", json={"query": "Impact of quantum computing"})
    assert resp.status_code == 200
    assert resp.json()["dossier_id"] == "topic_20261205"

    async def failing_ainvoke(_payload):
        raise RuntimeError("secret-internal-key-path /app/secrets")

    monkeypatch.setattr(api.research_graph, "ainvoke", failing_ainvoke)
    err_resp = client.post("/research", json={"query": "Impact of quantum computing"})
    assert err_resp.status_code == 500
    assert "secret-internal-key-path" not in err_resp.json()["detail"]


def test_stream_research_emits_dossier_id_and_sanitizes_errors(client, monkeypatch):
    async def fake_astream(_payload, stream_mode="updates"):
        yield {"synthesize": {"round_num": 1}}
        yield {"report": {"report_markdown": "# Report", "dossier_id": "dossier_abc"}}

    monkeypatch.setattr(api.research_graph, "astream", fake_astream)
    with client.stream("GET", "/research/stream?query=Quantum+computing+impact") as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())

    events = [
        json.loads(line.removeprefix("data: "))
        for line in body.splitlines()
        if line.startswith("data: ")
    ]
    end_events = [e for e in events if e.get("node") == "END"]
    assert len(end_events) == 1
    assert end_events[0]["dossier_id"] == "dossier_abc"
    assert end_events[0]["report"] == "# Report"

    async def failing_astream(_payload, stream_mode="updates"):
        raise RuntimeError("internal-leak-token-123")
        yield {}

    monkeypatch.setattr(api.research_graph, "astream", failing_astream)
    with client.stream("GET", "/research/stream?query=Quantum+computing+impact") as err_resp:
        err_body = "".join(err_resp.iter_text())

    assert "internal-leak-token-123" not in err_body
    assert '"error"' in err_body


def test_stream_research_enforces_timeout(client, monkeypatch):
    monkeypatch.setattr(api, "REQUEST_TIMEOUT", 0.05)

    async def slow_astream(_payload, stream_mode="updates"):
        await asyncio.sleep(0.5)
        yield {"report": {"report_markdown": "# Late", "dossier_id": "x"}}

    monkeypatch.setattr(api.research_graph, "astream", slow_astream)
    with client.stream("GET", "/research/stream?query=Quantum+computing+impact") as resp:
        body = "".join(resp.iter_text())

    assert '"error"' in body
    assert "timed out" in body.lower()


def test_api_auth_enforces_key_and_fails_closed_in_production(client, monkeypatch):
    monkeypatch.setenv("BACKEND_API_KEY", "super-secret-backend-key")
    monkeypatch.delenv("K_SERVICE", raising=False)

    # Health endpoints remain open for load balancer probes
    assert client.get("/health").status_code == 200

    for path in ("/reports", "/reports/missing.md", "/research/stream?query=Quantum+computing+impact"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"X-API-Key": "wrong-key"}).status_code == 401

    assert client.post("/research", json={"query": "Impact of quantum computing"}).status_code == 401

    # Valid X-API-Key and Bearer token succeed
    assert client.get("/reports", headers={"X-API-Key": "super-secret-backend-key"}).status_code == 200
    assert (
        client.get("/reports", headers={"Authorization": "Bearer super-secret-backend-key"}).status_code
        == 200
    )

    # Fail closed in production / Cloud Run when BACKEND_API_KEY is unset
    monkeypatch.delenv("BACKEND_API_KEY", raising=False)
    monkeypatch.setenv("K_SERVICE", "anveshaka-backend")
    assert client.get("/reports").status_code == 503
    assert client.post("/research", json={"query": "Impact of quantum computing"}).status_code == 503


def test_research_rate_limit_returns_429(client, monkeypatch):
    monkeypatch.setenv("RESEARCH_RATE_LIMIT", "2")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SECONDS", "60")

    async def fake_ainvoke(_payload):
        return {"report_markdown": "# OK", "dossier_id": "ok_1"}

    monkeypatch.setattr(api.research_graph, "ainvoke", fake_ainvoke)

    assert client.post("/research", json={"query": "First valid research topic"}).status_code == 200
    assert client.post("/research", json={"query": "Second valid research topic"}).status_code == 200
    third = client.post("/research", json={"query": "Third valid research topic"})
    assert third.status_code == 429
    assert "Retry-After" in third.headers


def test_research_concurrency_limit_returns_429_and_releases(client, monkeypatch):
    monkeypatch.setenv("MAX_CONCURRENT_RESEARCH", "1")
    monkeypatch.setattr(api, "_active_research_count", 1)

    busy = client.post("/research", json={"query": "Concurrent limit check query"})
    assert busy.status_code == 429

    monkeypatch.setattr(api, "_active_research_count", 0)

    async def fake_ainvoke(_payload):
        return {"report_markdown": "# OK", "dossier_id": "ok_2"}

    monkeypatch.setattr(api.research_graph, "ainvoke", fake_ainvoke)
    ok = client.post("/research", json={"query": "Concurrent limit released query"})
    assert ok.status_code == 200
    assert api._active_research_count == 0


def test_security_headers_and_cors_allowlist(client):
    resp = client.get("/reports")
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("referrer-policy") == "no-referrer"
    assert "no-store" in resp.headers.get("cache-control", "")

    preflight = client.options(
        "/research",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "X-API-Key, Content-Type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "http://localhost:3000"
    allowed_methods = preflight.headers.get("access-control-allow-methods", "")
    assert "DELETE" not in allowed_methods


@pytest.mark.anyio
async def test_list_reports_sorts_mixed_db_and_loose_files_descending(client, isolated_api_store):
    import os

    store, reports_dir = isolated_api_store
    await store.save_dossier(
        ResearchRecord(
            id="older_db",
            query="Older DB report",
            report_markdown="# Older DB",
            created_at="2026-12-01T10:00:00",
        )
    )
    loose_path = reports_dir / "newer_loose.md"
    loose_path.write_text("# Newer Loose", encoding="utf-8")
    future_ts = datetime(2026, 12, 8, 12, 0, 0).timestamp()
    os.utime(loose_path, (future_ts, future_ts))

    resp = client.get("/reports")
    assert resp.status_code == 200
    filenames = [item["filename"] for item in resp.json()]
    assert filenames == ["newer_loose.md", "older_db.md"]


def test_stream_research_reflect_emits_will_continue_respecting_max_rounds(client, monkeypatch):
    from schemas.schema import SubQuestionVerdict

    monkeypatch.setenv("MAX_ROUNDS", "1")

    async def fake_astream(_payload, stream_mode="updates"):
        yield {
            "reflect": {
                "round_num": 2,
                "verdicts": [SubQuestionVerdict(sub_question_id="sq_1", verdict="needs_more", gap="x")],
            }
        }
        yield {"report": {"report_markdown": "# Done", "dossier_id": "done_1"}}

    monkeypatch.setattr(api.research_graph, "astream", fake_astream)
    with client.stream("GET", "/research/stream?query=Quantum+computing+impact") as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())

    events = [
        json.loads(line.removeprefix("data: "))
        for line in body.splitlines()
        if line.startswith("data: ")
    ]
    reflect_events = [e for e in events if e.get("node") == "reflect"]
    assert len(reflect_events) == 1
    assert reflect_events[0]["will_continue"] is False
