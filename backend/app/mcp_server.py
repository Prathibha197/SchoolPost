from __future__ import annotations

import argparse
import os
from typing import Optional

from mcp.server.fastmcp import FastMCP

from app.config import get_settings
from app.crypto import TokenCipher
from app.db import Database, item_matches_grade
from app.demo_seed import seed_demo_household
from app.gmail import LiveGmailProvider, MockGmailProvider, sync_parent_gmail
from app.llm import GeminiLLMProvider, MockLLMProvider
from app.models import ItemStatus, ItemUpdateRequest
from app.qa import retrieve_relevant_chunks_with_warning
from app.vectorstore import VectorStore


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="School Post Read-Only MCP Server")
    parser.add_argument(
        "--household-id",
        default=os.getenv("SCHOOLPOST_HOUSEHOLD_ID", "household-demo"),
        help="Household ID this MCP server is scoped to (never accepted from tool arguments).",
    )
    return parser.parse_args()


def _create_runtime(household_id: str):
    cfg = get_settings()
    db = Database(cfg.db_path)
    db.ensure_household(household_id)
    llm = (
        GeminiLLMProvider(
            api_key=cfg.gemini_api_key,
            model=cfg.gemini_model,
            embedding_model=cfg.gemini_embedding_model,
        )
        if cfg.llm_provider == "gemini" and cfg.gemini_api_key
        else MockLLMProvider()
    )
    vstore = VectorStore(
        ":memory:" if cfg.db_path == ":memory:" else cfg.chroma_path
    )
    gmail = (
        LiveGmailProvider(
            client_id=cfg.google_client_id,
            client_secret=cfg.google_client_secret,
            redirect_uri=cfg.google_redirect_uri,
        )
        if cfg.google_client_id and cfg.google_client_secret
        else MockGmailProvider()
    )
    cipher = TokenCipher(cfg.encryption_key or None)
    return db, llm, vstore, gmail, cipher


def build_mcp_server(household_id: str) -> FastMCP:
    """
    Build an MCP server permanently locked to a single household_id from launch args/env.
    No tool accepts household_id as an input parameter, and no tool can send, delete,
    move, or edit email.
    """
    mcp = FastMCP("School Post", json_response=True)
    db, llm, vstore, gmail, cipher = _create_runtime(household_id)

    @mcp.tool()
    def list_items(
        status: str = "open",
        grade: Optional[str] = None,
        due_before: Optional[str] = None,
    ) -> dict:
        """
        List school items (homework, tests, projects, events, parent actions) for this household.
        status: 'open', 'done', or 'all'
        grade: optional grade override (e.g. '2', 'K', 'All'); defaults to household child_grade
        due_before: optional ISO date YYYY-MM-DD
        """
        status_filter: Optional[ItemStatus] = None
        if status in ("open", "done"):
            status_filter = status  # type: ignore[assignment]

        settings = db.get_household_settings(household_id)
        target_grade = grade or settings.child_grade
        items = db.list_items(
            household_id,
            status=status_filter,
            apply_grade_filter=False,
        )
        filtered = [i for i in items if item_matches_grade(i, target_grade)]
        if due_before:
            filtered = [
                i for i in filtered if i.due_date is not None and i.due_date <= due_before
            ]
        return {
            "household_id": household_id,
            "count": len(filtered),
            "items": [i.model_dump() for i in filtered],
        }

    @mcp.tool()
    def get_item(id: str) -> dict:
        """Fetch a single school item by ID for this household."""
        items = db.list_items(household_id, apply_grade_filter=False)
        match = next((i for i in items if i.id == id), None)
        if not match:
            return {"error": f"Item {id} not found for household"}
        return {"item": match.model_dump()}

    @mcp.tool()
    def mark_done(id: str) -> dict:
        """Mark a school item as done (only changes status='done' for this household)."""
        try:
            updated = db.update_item(
                household_id, id, ItemUpdateRequest(status="done")
            )
            return {"item": updated.model_dump()}
        except KeyError:
            return {"error": f"Item {id} not found for household"}

    @mcp.tool()
    def search_emails(query: str) -> dict:
        """Search cleaned, chunked school emails using RAG retrieval for this household."""
        chunks, history, embed_warning = retrieve_relevant_chunks_with_warning(
            question=query,
            db=db,
            llm=llm,
            vector_store=vstore,
            household_id=household_id,
        )
        return {
            "household_id": household_id,
            "vector_backend": vstore.backend_name,
            "embedding_mode": llm.embedding_mode,
            "embedding_warning": embed_warning,
            "chunks": [c.model_dump() for c in chunks],
            "history": [h.model_dump() for h in history],
        }

    @mcp.tool()
    def sync_mailbox() -> dict:
        """
        Read-only mailbox sync for this household. Syncs connected read-only Gmail
        accounts, or seeds demo school emails when no Gmail account is connected.
        """
        parents = db.list_parents(household_id)
        connected = [p for p in parents if p.connected]
        if not connected:
            ingested = seed_demo_household(
                db, llm, household_id=household_id, vector_store=vstore
            )
            return {
                "mode": "demo",
                "synced_emails": ingested,
                "items_affected": ingested,
            }

        total_synced = 0
        total_items = 0
        for parent in connected:
            res = sync_parent_gmail(
                db=db,
                llm=llm,
                gmail=gmail,
                cipher=cipher,
                household_id=household_id,
                parent_id=parent.id,
                vector_store=vstore,
            )
            total_synced += res.synced_emails
            total_items += res.items_affected
        return {
            "mode": "gmail_readonly",
            "synced_emails": total_synced,
            "items_affected": total_items,
        }

    return mcp


def main() -> None:
    args = _parse_args()
    server = build_mcp_server(args.household_id)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
