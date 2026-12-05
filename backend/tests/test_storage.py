import os
import shutil
import sqlite3
import tempfile
import pytest
from storage import SQLiteDossierStore, validate_dossier_id, safe_resolve_under
from schemas.schema import ResearchRecord


@pytest.fixture
def temp_store(tmp_path):
    store = SQLiteDossierStore(storage_dir=str(tmp_path))
    yield store


def test_validate_dossier_id_strips_suffix_and_rejects_traversal():
    assert validate_dossier_id("my_report.md") == "my_report"
    assert validate_dossier_id("report.md.bak") == "report.md.bak"
    for bad in ("", "   ", ".", "..", "../README.md", "..\\README.md", "a/b", "a\\b", "foo..bar", "bad name"):
        with pytest.raises(ValueError):
            validate_dossier_id(bad)


def test_safe_resolve_under_blocks_escape(tmp_path):
    with pytest.raises(ValueError):
        safe_resolve_under(str(tmp_path), "../outside.md")
    resolved = safe_resolve_under(str(tmp_path), "valid_id.md")
    assert resolved.parent == tmp_path.resolve()


@pytest.mark.anyio
async def test_save_and_get_dossier(temp_store):
    record = ResearchRecord(
        id="quantum_cryptography_20261020",
        query="Impact of quantum computing on cryptography",
        report_markdown="# Executive Summary\nQuantum computing threatens RSA...",
        intent="analysis",
        architecture="multi_question",
        scope="moderate",
        entities=["quantum computing", "RSA", "lattice cryptography"],
        sub_questions=["How does Shor's algorithm work?", "What are post-quantum standards?"],
        sources_count=8,
        claims_count=24,
        rounds_executed=2,
        created_at="2026-10-20T00:00:00Z",
        read_time_minutes=4,
    )

    saved_id = await temp_store.save_dossier(record)
    assert saved_id == "quantum_cryptography_20261020"

    retrieved = await temp_store.get_dossier("quantum_cryptography_20261020")
    assert retrieved is not None
    assert retrieved.id == record.id
    assert retrieved.query == record.query
    assert retrieved.report_markdown == record.report_markdown
    assert retrieved.sources_count == 8
    assert len(retrieved.entities) == 3


@pytest.mark.anyio
async def test_get_and_delete_dossier_reject_traversal(temp_store):
    with pytest.raises(ValueError):
        await temp_store.get_dossier("../README.md")
    with pytest.raises(ValueError):
        await temp_store.delete_dossier("..\\README.md")


@pytest.mark.anyio
async def test_list_and_delete_dossiers(temp_store):
    record1 = ResearchRecord(
        id="dossier_1",
        query="Query 1",
        report_markdown="Content 1",
        created_at="2026-10-20T01:00:00Z",
    )
    record2 = ResearchRecord(
        id="dossier_2",
        query="Query 2",
        report_markdown="Content 2",
        created_at="2026-10-20T02:00:00Z",
    )

    await temp_store.save_dossier(record1)
    await temp_store.save_dossier(record2)

    dossiers = await temp_store.list_dossiers()
    assert len(dossiers) == 2
    assert dossiers[0].id == "dossier_2"
    assert dossiers[1].id == "dossier_1"

    deleted = await temp_store.delete_dossier("dossier_1")
    assert deleted is True

    remaining = await temp_store.list_dossiers()
    assert len(remaining) == 1
    assert remaining[0].id == "dossier_2"


def test_dossier_db_path_does_not_override_explicit_storage_dir(monkeypatch, tmp_path):
    other_db = tmp_path / "other" / "prod.db"
    monkeypatch.setenv("DOSSIER_DB_PATH", str(other_db))
    explicit_dir = tmp_path / "explicit"
    store = SQLiteDossierStore(storage_dir=str(explicit_dir))
    assert store.db_path == os.path.join(str(explicit_dir), "dossiers.db")
    assert not other_db.exists()


@pytest.mark.anyio
async def test_sqlite_wal_mode_and_connections_closed():
    tmp_dir = tempfile.mkdtemp()
    store = SQLiteDossierStore(storage_dir=tmp_dir)
    await store.save_dossier(
        ResearchRecord(id="lock_test", query="Lock", report_markdown="Body", created_at="2026-10-20T00:00:00Z")
    )
    await store.get_dossier("lock_test")
    await store.list_dossiers()

    conn = sqlite3.connect(store.db_path)
    mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    conn.close()
    assert mode.lower() == "wal"

    # Strict rmtree (no ignore_errors=True) catches leaked open SQLite file handles on Windows
    shutil.rmtree(tmp_dir)


@pytest.mark.anyio
async def test_list_dossier_summaries_and_null_guards(temp_store):
    with sqlite3.connect(temp_store.db_path) as conn:
        conn.execute(
            """
            INSERT INTO dossiers (id, query, report_markdown, sources_count, claims_count, rounds_executed, created_at, read_time_minutes)
            VALUES (?, ?, ?, NULL, NULL, NULL, ?, NULL)
            """,
            ("null_row", "Null test", "Hello 🌍", "2026-10-20T03:00:00Z"),
        )
        conn.commit()

    rec = await temp_store.get_dossier("null_row")
    assert rec is not None
    assert rec.sources_count == 0
    assert rec.claims_count == 0
    assert rec.rounds_executed == 1
    assert rec.read_time_minutes == 1

    summaries = await temp_store.list_dossier_summaries(limit=10)
    assert len(summaries) == 1
    assert summaries[0]["id"] == "null_row"
    assert summaries[0]["size_bytes"] == len("Hello 🌍".encode("utf-8"))
    assert "report_markdown" not in summaries[0]
