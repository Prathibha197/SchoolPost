from __future__ import annotations

import json
import logging
import math
import sqlite3
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class RetrievedEmailChunk(BaseModel):
    source_message_id: str
    sender: str
    subject: str
    email_sent_date: str
    clean_text: str
    distance: float = 0.0


def _cosine_distance(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 1.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 1.0
    return 1.0 - (dot / (na * nb))


class _SQLiteVectorFallback:
    """Pure-Python SQLite cosine vector store used if native Chroma DLLs are blocked by OS policy."""

    def __init__(self, persist_path: Optional[str]) -> None:
        if persist_path and persist_path != ":memory:":
            db_file = Path(persist_path) / "vectors_fallback.db"
            db_file.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(db_file), check_same_thread=False)
        else:
            self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS email_vectors (
                doc_id TEXT PRIMARY KEY,
                household_id TEXT NOT NULL,
                owner_parent_id TEXT NOT NULL,
                source_message_id TEXT NOT NULL,
                sender TEXT NOT NULL,
                subject TEXT NOT NULL,
                email_sent_date TEXT NOT NULL,
                document TEXT NOT NULL,
                embedding_json TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def upsert(
        self,
        doc_id: str,
        embedding: list[float],
        document: str,
        metadata: dict[str, str],
    ) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO email_vectors
                    (doc_id, household_id, owner_parent_id, source_message_id, sender, subject, email_sent_date, document, embedding_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(doc_id) DO UPDATE SET
                    owner_parent_id = excluded.owner_parent_id,
                    sender = excluded.sender,
                    subject = excluded.subject,
                    email_sent_date = excluded.email_sent_date,
                    document = excluded.document,
                    embedding_json = excluded.embedding_json
                """,
                (
                    doc_id,
                    metadata["household_id"],
                    metadata["owner_parent_id"],
                    metadata["source_message_id"],
                    metadata["sender"],
                    metadata["subject"],
                    metadata["email_sent_date"],
                    document,
                    json.dumps(embedding),
                ),
            )

    def query(
        self,
        household_id: str,
        query_embedding: list[float],
        top_k: int,
    ) -> list[RetrievedEmailChunk]:
        rows = self._conn.execute(
            "SELECT * FROM email_vectors WHERE household_id = ?",
            (household_id,),
        ).fetchall()
        scored: list[RetrievedEmailChunk] = []
        for r in rows:
            emb = json.loads(r["embedding_json"])
            dist = _cosine_distance(query_embedding, emb)
            scored.append(
                RetrievedEmailChunk(
                    source_message_id=r["source_message_id"],
                    sender=r["sender"],
                    subject=r["subject"],
                    email_sent_date=r["email_sent_date"],
                    clean_text=r["document"],
                    distance=dist,
                )
            )
        scored.sort(key=lambda c: c.distance)
        return scored[:top_k]

    def delete_by_parent(self, household_id: str, owner_parent_id: str) -> None:
        with self._conn:
            self._conn.execute(
                "DELETE FROM email_vectors WHERE household_id = ? AND owner_parent_id = ?",
                (household_id, owner_parent_id),
            )


class VectorStore:
    """Chroma vector store scoped strictly by household_id (with pure-Python fallback if native DLLs are blocked)."""

    def __init__(self, persist_path: Optional[str] = None) -> None:
        self._collection: Any = None
        self._fallback: Optional[_SQLiteVectorFallback] = None
        self.backend_name = "chromadb"

        try:
            import chromadb

            if persist_path and persist_path != ":memory:":
                Path(persist_path).mkdir(parents=True, exist_ok=True)
                client = chromadb.PersistentClient(path=persist_path)
            else:
                client = chromadb.EphemeralClient()
            self._collection = client.get_or_create_collection(name="school_emails")
        except (ImportError, OSError) as exc:
            logger.warning(
                "Chroma native library unavailable (%s); using pure-Python SQLite vector fallback.",
                exc,
            )
            self.backend_name = "sqlite_fallback"
            self._fallback = _SQLiteVectorFallback(persist_path)

    def upsert_email(
        self,
        household_id: str,
        owner_parent_id: Optional[str],
        source_message_id: str,
        sender: str,
        subject: str,
        email_sent_date: str,
        clean_text: str,
        embedding: list[float],
    ) -> None:
        doc_id = f"{household_id}:{source_message_id}"
        document = f"Subject: {subject}\nDate: {email_sent_date}\n\n{clean_text}"
        metadata: dict[str, str] = {
            "household_id": household_id,
            "owner_parent_id": owner_parent_id or "",
            "source_message_id": source_message_id,
            "sender": sender,
            "subject": subject,
            "email_sent_date": email_sent_date,
        }
        if self._fallback is not None:
            self._fallback.upsert(doc_id, embedding, document, metadata)
            return
        self._collection.upsert(
            ids=[doc_id],
            embeddings=[embedding],
            documents=[document],
            metadatas=[metadata],
        )

    def query(
        self,
        household_id: str,
        query_embedding: list[float],
        top_k: int = 4,
    ) -> list[RetrievedEmailChunk]:
        if self._fallback is not None:
            return self._fallback.query(household_id, query_embedding, top_k)

        if self._collection.count() == 0:
            return []
        result = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where={"household_id": household_id},
        )
        ids = (result.get("ids") or [[]])[0]
        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        dists = (result.get("distances") or [[]])[0]

        chunks: list[RetrievedEmailChunk] = []
        for idx, _doc_id in enumerate(ids):
            meta = metas[idx] or {}
            if meta.get("household_id") != household_id:
                continue
            chunks.append(
                RetrievedEmailChunk(
                    source_message_id=str(meta.get("source_message_id", "")),
                    sender=str(meta.get("sender", "")),
                    subject=str(meta.get("subject", "")),
                    email_sent_date=str(meta.get("email_sent_date", "")),
                    clean_text=str(docs[idx] or ""),
                    distance=float(dists[idx]) if idx < len(dists) else 0.0,
                )
            )
        return chunks

    def delete_by_parent(self, household_id: str, owner_parent_id: str) -> None:
        if self._fallback is not None:
            self._fallback.delete_by_parent(household_id, owner_parent_id)
            return
        if self._collection.count() == 0:
            return
        self._collection.delete(
            where={
                "$and": [
                    {"household_id": household_id},
                    {"owner_parent_id": owner_parent_id},
                ]
            }
        )
