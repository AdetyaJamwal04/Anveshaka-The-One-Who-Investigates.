"""
Dossier & Knowledge Persistence Layer for Anveshaka.
Provides structured storage, indexing, and retrieval of research dossiers.
"""

import asyncio
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from weakref import WeakKeyDictionary
from schemas.schema import ResearchRecord

_VALID_ID_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


def get_default_reports_dir() -> str:
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    root_dir = os.path.dirname(backend_dir)
    return os.path.join(root_dir, "reports")


def validate_dossier_id(raw_id: str) -> str:
    """Strip optional trailing .md and reject empty or path-traversal identifiers."""
    clean_id = (raw_id or "").strip().removesuffix(".md")
    if (
        not clean_id
        or clean_id in (".", "..")
        or ".." in clean_id
        or "/" in clean_id
        or "\\" in clean_id
        or not _VALID_ID_RE.match(clean_id)
    ):
        raise ValueError(f"Invalid dossier identifier: {raw_id!r}")
    return clean_id


def safe_resolve_under(base_dir: str, filename: str) -> Path:
    """Resolve filename strictly inside base_dir, rejecting path escapes."""
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        raise ValueError(f"Invalid filename: {filename!r}")
    base = Path(base_dir).resolve()
    target = (base / filename).resolve()
    if target == base or not target.is_relative_to(base):
        raise ValueError(f"Path escapes base directory: {filename!r}")
    return target


class SQLiteDossierStore:
    """
    SQLite-backed persistence store.
    Stores full metadata, relational indexes, and writes human-readable markdown files.
    """

    def __init__(self, storage_dir: Optional[str] = None):
        explicit_dir = storage_dir is not None
        if storage_dir is None:
            storage_dir = get_default_reports_dir()

        self.storage_dir = storage_dir
        os.makedirs(self.storage_dir, exist_ok=True)
        if explicit_dir:
            self.db_path = os.path.join(self.storage_dir, "dossiers.db")
        else:
            self.db_path = os.getenv("DOSSIER_DB_PATH") or os.path.join(self.storage_dir, "dossiers.db")
        db_parent = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(db_parent, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, timeout=30.0)

    def _init_db(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS dossiers (
                    id TEXT PRIMARY KEY,
                    query TEXT NOT NULL,
                    report_markdown TEXT NOT NULL,
                    intent TEXT,
                    architecture TEXT,
                    scope TEXT,
                    entities TEXT,
                    sub_questions TEXT,
                    sources_count INTEGER DEFAULT 0,
                    claims_count INTEGER DEFAULT 0,
                    rounds_executed INTEGER DEFAULT 1,
                    created_at TEXT NOT NULL,
                    read_time_minutes INTEGER DEFAULT 1
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_dossiers_created_at ON dossiers (created_at DESC)")
            conn.commit()

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> ResearchRecord:
        return ResearchRecord(
            id=row["id"],
            query=row["query"],
            report_markdown=row["report_markdown"],
            intent=row["intent"] or "research",
            architecture=row["architecture"] or "multi_question",
            scope=row["scope"] or "moderate",
            entities=json.loads(row["entities"]) if row["entities"] else [],
            sub_questions=json.loads(row["sub_questions"]) if row["sub_questions"] else [],
            sources_count=row["sources_count"] or 0,
            claims_count=row["claims_count"] or 0,
            rounds_executed=row["rounds_executed"] or 1,
            created_at=row["created_at"],
            read_time_minutes=row["read_time_minutes"] or 1,
        )

    async def save_dossier(self, record: ResearchRecord) -> str:
        clean_id = validate_dossier_id(record.id)
        md_path = safe_resolve_under(self.storage_dir, f"{clean_id}.md")

        def _write() -> str:
            with closing(self._connect()) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO dossiers (
                        id, query, report_markdown, intent, architecture, scope,
                        entities, sub_questions, sources_count, claims_count,
                        rounds_executed, created_at, read_time_minutes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    clean_id,
                    record.query,
                    record.report_markdown,
                    record.intent,
                    record.architecture,
                    record.scope,
                    json.dumps(record.entities),
                    json.dumps(record.sub_questions),
                    record.sources_count,
                    record.claims_count,
                    record.rounds_executed,
                    record.created_at,
                    record.read_time_minutes,
                ))
                conn.commit()

            with open(md_path, "w", encoding="utf-8") as f:
                f.write(record.report_markdown)

            return clean_id

        return await asyncio.to_thread(_write)

    async def get_dossier(self, dossier_id: str) -> Optional[ResearchRecord]:
        clean_id = validate_dossier_id(dossier_id)
        md_path = safe_resolve_under(self.storage_dir, f"{clean_id}.md")

        def _read() -> Optional[ResearchRecord]:
            with closing(self._connect()) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute("SELECT * FROM dossiers WHERE id = ?", (clean_id,))
                row = cursor.fetchone()
                if row:
                    return self._row_to_record(row)

            if md_path.is_file():
                content = md_path.read_text(encoding="utf-8")
                words = len(content.split())
                stat = md_path.stat()
                return ResearchRecord(
                    id=clean_id,
                    query=clean_id.replace("_", " "),
                    report_markdown=content,
                    created_at=datetime.fromtimestamp(stat.st_mtime).isoformat(),
                    read_time_minutes=max(1, words // 200),
                )
            return None

        return await asyncio.to_thread(_read)

    async def list_dossiers(self, limit: int = 50) -> List[ResearchRecord]:
        def _list() -> List[ResearchRecord]:
            with closing(self._connect()) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    "SELECT * FROM dossiers ORDER BY created_at DESC LIMIT ?", (limit,)
                )
                return [self._row_to_record(row) for row in cursor.fetchall()]

        return await asyncio.to_thread(_list)

    async def list_dossier_summaries(self, limit: int = 100) -> List[Dict[str, Any]]:
        """List dossier metadata and UTF-8 byte sizes without loading full markdown blobs."""
        def _list() -> List[Dict[str, Any]]:
            with closing(self._connect()) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    """
                    SELECT id, query, intent, sources_count, claims_count,
                           created_at, read_time_minutes,
                           LENGTH(CAST(report_markdown AS BLOB)) AS size_bytes
                    FROM dossiers
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                )
                return [
                    {
                        "id": row["id"],
                        "query": row["query"],
                        "intent": row["intent"] or "research",
                        "sources_count": row["sources_count"] or 0,
                        "claims_count": row["claims_count"] or 0,
                        "created_at": row["created_at"],
                        "read_time_minutes": row["read_time_minutes"] or 1,
                        "size_bytes": row["size_bytes"] or 0,
                    }
                    for row in cursor.fetchall()
                ]

        return await asyncio.to_thread(_list)

    async def delete_dossier(self, dossier_id: str) -> bool:
        clean_id = validate_dossier_id(dossier_id)
        md_path = safe_resolve_under(self.storage_dir, f"{clean_id}.md")

        def _delete() -> bool:
            with closing(self._connect()) as conn:
                cursor = conn.execute("DELETE FROM dossiers WHERE id = ?", (clean_id,))
                conn.commit()
                deleted = cursor.rowcount > 0

            if md_path.is_file():
                md_path.unlink()
                deleted = True

            return deleted

        return await asyncio.to_thread(_delete)


class FirestoreDossierStore:
    """
    Cloud Firestore-backed persistence store for stateless Cloud Run deployments.
    Shares the exact async contract of SQLiteDossierStore without local disk state.
    """

    def __init__(
        self,
        collection_name: Optional[str] = None,
        client: Optional[Any] = None,
    ):
        self.collection_name = (
            collection_name or os.getenv("FIRESTORE_COLLECTION") or "dossiers"
        ).strip() or "dossiers"
        self.database = (os.getenv("FIRESTORE_DATABASE") or "").strip() or None
        self._injected_client = client
        self._clients: WeakKeyDictionary[asyncio.AbstractEventLoop, Any] = WeakKeyDictionary()

    def _get_client(self) -> Any:
        if self._injected_client is not None:
            return self._injected_client
        loop = asyncio.get_running_loop()
        client = self._clients.get(loop)
        if client is None:
            from google.cloud import firestore

            kwargs: Dict[str, Any] = {}
            if self.database:
                kwargs["database"] = self.database
            client = firestore.AsyncClient(**kwargs)
            self._clients[loop] = client
        return client

    def _collection(self) -> Any:
        return self._get_client().collection(self.collection_name)

    @staticmethod
    def _doc_to_record(doc_id: str, data: Dict[str, Any]) -> ResearchRecord:
        entities_raw = data.get("entities")
        sub_qs_raw = data.get("sub_questions")
        return ResearchRecord(
            id=str(data.get("id") or doc_id),
            query=str(data.get("query") or doc_id),
            report_markdown=str(data.get("report_markdown") or ""),
            intent=str(data.get("intent") or "research"),
            architecture=str(data.get("architecture") or "multi_question"),
            scope=str(data.get("scope") or "moderate"),
            entities=list(entities_raw) if isinstance(entities_raw, list) else [],
            sub_questions=list(sub_qs_raw) if isinstance(sub_qs_raw, list) else [],
            sources_count=int(data.get("sources_count") or 0),
            claims_count=int(data.get("claims_count") or 0),
            rounds_executed=int(data.get("rounds_executed") or 1),
            created_at=str(data.get("created_at") or datetime.now().isoformat()),
            read_time_minutes=int(data.get("read_time_minutes") or 1),
        )

    async def save_dossier(self, record: ResearchRecord) -> str:
        clean_id = validate_dossier_id(record.id)
        payload = record.model_dump()
        payload["id"] = clean_id
        await self._collection().document(clean_id).set(payload)
        return clean_id

    async def get_dossier(self, dossier_id: str) -> Optional[ResearchRecord]:
        clean_id = validate_dossier_id(dossier_id)
        snap = await self._collection().document(clean_id).get()
        if not snap.exists:
            return None
        data = snap.to_dict() or {}
        return self._doc_to_record(clean_id, data)

    async def list_dossiers(self, limit: int = 50) -> List[ResearchRecord]:
        from google.cloud import firestore

        query = (
            self._collection()
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(limit)
        )
        records: List[ResearchRecord] = []
        async for snap in query.stream():
            data = snap.to_dict() or {}
            records.append(self._doc_to_record(snap.id, data))
        return records

    async def list_dossier_summaries(self, limit: int = 100) -> List[Dict[str, Any]]:
        from google.cloud import firestore

        query = (
            self._collection()
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(limit)
        )
        summaries: List[Dict[str, Any]] = []
        async for snap in query.stream():
            data = snap.to_dict() or {}
            markdown = str(data.get("report_markdown") or "")
            summaries.append(
                {
                    "id": str(data.get("id") or snap.id),
                    "query": str(data.get("query") or snap.id),
                    "intent": str(data.get("intent") or "research"),
                    "sources_count": int(data.get("sources_count") or 0),
                    "claims_count": int(data.get("claims_count") or 0),
                    "created_at": str(data.get("created_at") or datetime.now().isoformat()),
                    "read_time_minutes": int(data.get("read_time_minutes") or 1),
                    "size_bytes": len(markdown.encode("utf-8")),
                }
            )
        return summaries

    async def delete_dossier(self, dossier_id: str) -> bool:
        clean_id = validate_dossier_id(dossier_id)
        doc_ref = self._collection().document(clean_id)
        snap = await doc_ref.get()
        if not snap.exists:
            return False
        await doc_ref.delete()
        return True


DossierStore = SQLiteDossierStore | FirestoreDossierStore

_STORE_INSTANCE: Optional[DossierStore] = None
_STORE_MODE: Optional[str] = None


def get_dossier_store() -> DossierStore:
    global _STORE_INSTANCE, _STORE_MODE
    mode = (os.getenv("DOSSIER_STORE") or "").strip().lower()
    if mode not in ("firestore", "sqlite"):
        mode = "sqlite"
    if _STORE_INSTANCE is None or _STORE_MODE != mode:
        _STORE_INSTANCE = (
            FirestoreDossierStore() if mode == "firestore" else SQLiteDossierStore()
        )
        _STORE_MODE = mode
    return _STORE_INSTANCE
