from __future__ import annotations

import json
import logging
import math
import sqlite3
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class RetrievedEmailChunk(BaseModel):
    source_message_id: str
    sender: str
    subject: str
    email_sent_date: str
    chunk_index: int = 0
    content_hash: str = ""
    topic_key: str = ""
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


class VectorStoreBackend(ABC):
    """Single interface implemented by both Chroma and the SQLite cosine fallback."""

    backend_name: str

    @abstractmethod
    def upsert_chunks(
        self,
        household_id: str,
        owner_parent_id: Optional[str],
        source_message_id: str,
        sender: str,
        subject: str,
        email_sent_date: str,
        content_hash: str,
        topic_key: str,
        chunks: list[str],
        embeddings: list[list[float]],
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    def delete_by_message(self, household_id: str, source_message_id: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def delete_by_parent(self, household_id: str, owner_parent_id: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def query(
        self,
        household_id: str,
        query_embedding: list[float],
        top_k: int = 6,
    ) -> list[RetrievedEmailChunk]:
        raise NotImplementedError

    @abstractmethod
    def count(self, household_id: Optional[str] = None) -> int:
        raise NotImplementedError


class ChromaVectorBackend(VectorStoreBackend):
    backend_name = "chromadb"

    def __init__(self, persist_path: Optional[str]) -> None:
        import chromadb

        if persist_path and persist_path != ":memory:":
            Path(persist_path).mkdir(parents=True, exist_ok=True)
            self._client: Any = chromadb.PersistentClient(path=persist_path)
        else:
            self._client = chromadb.EphemeralClient()
        self._collection = self._client.get_or_create_collection(
            name="school_email_chunks",
            metadata={"hnsw:space": "cosine"},
        )

    def upsert_chunks(
        self,
        household_id: str,
        owner_parent_id: Optional[str],
        source_message_id: str,
        sender: str,
        subject: str,
        email_sent_date: str,
        content_hash: str,
        topic_key: str,
        chunks: list[str],
        embeddings: list[list[float]],
    ) -> None:
        if not chunks:
            return
        self.delete_by_message(household_id, source_message_id)
        ids: list[str] = []
        docs: list[str] = []
        metas: list[dict[str, Any]] = []
        for idx, chunk in enumerate(chunks):
            ids.append(f"{household_id}:{source_message_id}:{idx}")
            docs.append(chunk)
            metas.append(
                {
                    "household_id": household_id,
                    "owner_parent_id": owner_parent_id or "",
                    "source_message_id": source_message_id,
                    "sender": sender,
                    "subject": subject,
                    "email_sent_date": email_sent_date,
                    "chunk_index": idx,
                    "content_hash": content_hash,
                    "topic_key": topic_key,
                }
            )
        self._collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=docs,
            metadatas=metas,
        )

    def delete_by_message(self, household_id: str, source_message_id: str) -> None:
        if self._collection.count() == 0:
            return
        self._collection.delete(
            where={
                "$and": [
                    {"household_id": household_id},
                    {"source_message_id": source_message_id},
                ]
            }
        )

    def delete_by_parent(self, household_id: str, owner_parent_id: str) -> None:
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

    def query(
        self,
        household_id: str,
        query_embedding: list[float],
        top_k: int = 6,
    ) -> list[RetrievedEmailChunk]:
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
                    chunk_index=int(meta.get("chunk_index", 0)),
                    content_hash=str(meta.get("content_hash", "")),
                    topic_key=str(meta.get("topic_key", "")),
                    clean_text=str(docs[idx] or ""),
                    distance=float(dists[idx]) if idx < len(dists) else 0.0,
                )
            )
        return chunks

    def count(self, household_id: Optional[str] = None) -> int:
        if household_id is None:
            return int(self._collection.count())
        res = self._collection.get(where={"household_id": household_id})
        return len(res.get("ids") or [])


class SQLiteVectorBackend(VectorStoreBackend):
    """Pure-Python SQLite cosine vector store used when native Chroma DLLs are blocked."""

    backend_name = "sqlite_fallback"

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
            CREATE TABLE IF NOT EXISTS email_chunk_vectors (
                doc_id TEXT PRIMARY KEY,
                household_id TEXT NOT NULL,
                owner_parent_id TEXT NOT NULL,
                source_message_id TEXT NOT NULL,
                sender TEXT NOT NULL,
                subject TEXT NOT NULL,
                email_sent_date TEXT NOT NULL,
                chunk_index INTEGER NOT NULL,
                content_hash TEXT NOT NULL,
                topic_key TEXT NOT NULL,
                document TEXT NOT NULL,
                embedding_json TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def upsert_chunks(
        self,
        household_id: str,
        owner_parent_id: Optional[str],
        source_message_id: str,
        sender: str,
        subject: str,
        email_sent_date: str,
        content_hash: str,
        topic_key: str,
        chunks: list[str],
        embeddings: list[list[float]],
    ) -> None:
        if not chunks:
            return
        with self._conn:
            self._conn.execute(
                "DELETE FROM email_chunk_vectors WHERE household_id = ? AND source_message_id = ?",
                (household_id, source_message_id),
            )
            for idx, (chunk, emb) in enumerate(zip(chunks, embeddings)):
                doc_id = f"{household_id}:{source_message_id}:{idx}"
                self._conn.execute(
                    """
                    INSERT INTO email_chunk_vectors
                        (doc_id, household_id, owner_parent_id, source_message_id, sender, subject,
                         email_sent_date, chunk_index, content_hash, topic_key, document, embedding_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        doc_id,
                        household_id,
                        owner_parent_id or "",
                        source_message_id,
                        sender,
                        subject,
                        email_sent_date,
                        idx,
                        content_hash,
                        topic_key,
                        chunk,
                        json.dumps(emb),
                    ),
                )

    def delete_by_message(self, household_id: str, source_message_id: str) -> None:
        with self._conn:
            self._conn.execute(
                "DELETE FROM email_chunk_vectors WHERE household_id = ? AND source_message_id = ?",
                (household_id, source_message_id),
            )

    def delete_by_parent(self, household_id: str, owner_parent_id: str) -> None:
        with self._conn:
            self._conn.execute(
                "DELETE FROM email_chunk_vectors WHERE household_id = ? AND owner_parent_id = ?",
                (household_id, owner_parent_id),
            )

    def query(
        self,
        household_id: str,
        query_embedding: list[float],
        top_k: int = 6,
    ) -> list[RetrievedEmailChunk]:
        rows = self._conn.execute(
            "SELECT * FROM email_chunk_vectors WHERE household_id = ?",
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
                    chunk_index=int(r["chunk_index"]),
                    content_hash=r["content_hash"],
                    topic_key=r["topic_key"],
                    clean_text=r["document"],
                    distance=dist,
                )
            )
        scored.sort(key=lambda c: c.distance)
        return scored[:top_k]

    def count(self, household_id: Optional[str] = None) -> int:
        if household_id is None:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM email_chunk_vectors").fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM email_chunk_vectors WHERE household_id = ?",
                (household_id,),
            ).fetchone()
        return int(row["c"])


class VectorStore:
    """Facade wrapping ChromaVectorBackend with SQLiteVectorBackend fallback."""

    def __init__(
        self,
        persist_path: Optional[str] = None,
        backend: Optional[VectorStoreBackend] = None,
    ) -> None:
        if backend is not None:
            self.backend = backend
        else:
            try:
                self.backend = ChromaVectorBackend(persist_path)
            except (ImportError, OSError) as exc:
                logger.warning(
                    "Chroma native library unavailable (%s); using pure-Python SQLite vector fallback.",
                    exc,
                )
                self.backend = SQLiteVectorBackend(persist_path)
        self.backend_name = self.backend.backend_name

    def upsert_email_chunks(
        self,
        household_id: str,
        owner_parent_id: Optional[str],
        source_message_id: str,
        sender: str,
        subject: str,
        email_sent_date: str,
        content_hash: str,
        topic_key: str,
        chunks: list[str],
        embeddings: list[list[float]],
    ) -> None:
        self.backend.upsert_chunks(
            household_id=household_id,
            owner_parent_id=owner_parent_id,
            source_message_id=source_message_id,
            sender=sender,
            subject=subject,
            email_sent_date=email_sent_date,
            content_hash=content_hash,
            topic_key=topic_key,
            chunks=chunks,
            embeddings=embeddings,
        )

    def delete_by_message(self, household_id: str, source_message_id: str) -> None:
        self.backend.delete_by_message(household_id, source_message_id)

    def delete_by_parent(self, household_id: str, owner_parent_id: str) -> None:
        self.backend.delete_by_parent(household_id, owner_parent_id)

    def query(
        self,
        household_id: str,
        query_embedding: list[float],
        top_k: int = 6,
    ) -> list[RetrievedEmailChunk]:
        return self.backend.query(household_id, query_embedding, top_k=top_k)

    def count(self, household_id: Optional[str] = None) -> int:
        return self.backend.count(household_id)
