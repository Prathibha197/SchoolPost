from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.db import Database
from app.extractor import ingest_email
from app.llm import MockLLMProvider
from app.main import create_app
from app.models import RawEmailInput
from app.vectorstore import VectorStore


def test_chat_hybrid_routing_citations_refusal_and_isolation(tmp_path: Path) -> None:
    db_path = str(tmp_path / "phase6.db")
    chroma_path = str(tmp_path / "chroma")
    db = Database(db_path)
    db.ensure_household("hh-patel", child_grade="2", school_timezone="America/Chicago")
    db.ensure_household("hh-other", child_grade="2", school_timezone="America/Chicago")
    llm = MockLLMProvider()
    vstore = VectorStore(chroma_path)

    app = create_app(db=db, llm=llm, vector_store=vstore)
    with TestClient(app) as client:
        # Seed hh-patel with demo school emails (indexed into SQLite + VectorStore)
        seed_res = client.post("/api/households/hh-patel/demo/seed")
        assert seed_res.status_code == 200
        assert seed_res.json()["ingested_emails"] > 0

        # 1. Database-routed question via MCP list_items
        q_due = client.post(
            "/api/households/hh-patel/chat",
            json={"question": "What's due this week?"},
        )
        assert q_due.status_code == 200
        due_body = q_due.json()
        assert due_body["refused"] is False
        assert due_body["route"] == "database"
        assert "list_items" in due_body["tools_used"]
        assert len(due_body["sources"]) >= 1
        assert all(s["subject"] and s["email_sent_date"] for s in due_body["sources"])

        # 2. Retrieval-routed question via MCP search_emails
        q_policy = client.post(
            "/api/households/hh-patel/chat",
            json={"question": "What can my child wear on Fridays?"},
        )
        assert q_policy.status_code == 200
        pol_body = q_policy.json()
        assert pol_body["refused"] is False
        assert pol_body["route"] == "retrieval"
        assert "search_emails" in pol_body["tools_used"]
        assert "spirit shirt" in pol_body["answer"].lower()
        assert pol_body["sources"][0]["subject"] == "Friday spirit wear guidelines"
        assert pol_body["sources"][0]["email_sent_date"]

        # 3. Hybrid question needing both MCP tools
        q_both = client.post(
            "/api/households/hh-patel/chat",
            json={
                "question": "When is the Book Fair due and what are the Friday spirit wear guidelines?"
            },
        )
        assert q_both.status_code == 200
        both_body = q_both.json()
        assert both_body["refused"] is False
        assert both_body["route"] == "both"
        assert set(both_body["tools_used"]) == {"list_items", "search_emails"}
        assert len(both_body["sources"]) >= 2

        # 4. Unanswerable question must be refused cleanly
        q_unknown = client.post(
            "/api/households/hh-patel/chat",
            json={"question": "What is the summer camp bus fee?"},
        )
        assert q_unknown.status_code == 200
        unk_body = q_unknown.json()
        assert unk_body["refused"] is True
        assert unk_body["sources"] == []

        # 5. Household isolation in MCP retrieval
        ingest_email(
            db=db,
            llm=llm,
            household_id="hh-other",
            raw_email=RawEmailInput(
                message_id="other-msg-1",
                sender="office@other-school.example",
                subject="Other School Spirit Policy",
                sent_at="2026-10-12T08:00:00-05:00",
                text_body="Policy reminder: Students wear blue polos on Mondays.",
            ),
            vector_store=vstore,
        )
        other_q = client.post(
            "/api/households/hh-other/chat",
            json={"question": "What can my child wear on Fridays?"},
        )
        assert other_q.status_code == 200
        assert "Maple Grove" not in other_q.json()["answer"]
        assert all(
            s["subject"] != "Friday spirit wear guidelines"
            for s in other_q.json()["sources"]
        )

    db.close()
