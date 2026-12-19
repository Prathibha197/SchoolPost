from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import Database
from app.demo_seed import build_demo_raw_emails, seed_demo_household
from app.llm import GeminiLLMProvider, MockLLMProvider
from app.main import create_app, create_llm_provider
from app.vectorstore import VectorStore


def test_demo_mode_has_at_least_15_emails_and_covers_all_cases(tmp_path: Path) -> None:
    raw_emails = build_demo_raw_emails(today=date(2026, 10, 12))
    assert len(raw_emails) >= 15

    db = Database(str(tmp_path / "demo.db"))
    db.ensure_household("hh-demo", child_grade="2", school_timezone="America/Chicago")
    llm = MockLLMProvider()
    vstore = VectorStore(str(tmp_path / "chroma"))
    app = create_app(db=db, llm=llm, vector_store=vstore)
    with TestClient(app) as client:
        res = client.post("/api/households/hh-demo/demo/seed")
        assert res.status_code == 200
        assert res.json()["ingested_emails"] == len(raw_emails)

        emails = client.get("/api/households/hh-demo/emails").json()
        assert len(emails) == len(raw_emails)

        # Check Grade 2 filtered items vs Grade 5 item
        g2_items = client.get("/api/households/hh-demo/items").json()
        g2_titles = {i["title"] for i in g2_items}
        assert any("fractions practice packet" in t.lower() for t in g2_titles)
        assert any("spelling & vocabulary quiz" in t.lower() for t in g2_titles)
        assert any("solar system diorama project" in t.lower() for t in g2_titles)
        assert any("fall harvest reading night" in t.lower() for t in g2_titles)
        assert not any("grade 5" in t.lower() for t in g2_titles)

        # Duplicate reminder email merged with fractions homework (no duplicate task)
        fractions = [i for i in g2_items if "fractions practice packet" in i["title"].lower()]
        assert len(fractions) == 1
        assert len(fractions[0]["history"]) == 1

        # Date change override preserved on Spelling Bee
        bee = next(i for i in g2_items if "spelling bee" in i["title"].lower())
        assert len(bee["history"]) == 1
        assert bee["due_date"] is not None

        # Switching child grade to 5 reveals the Grade 5 item
        settings = client.get("/api/households/hh-demo/settings").json()
        settings["child_grade"] = "5"
        client.put("/api/households/hh-demo/settings", json=settings)
        g5_items = client.get("/api/households/hh-demo/items").json()
        assert any("grade 5 overnight nature camp" in i["title"].lower() for i in g5_items)

        # Chat works in demo mode without any Google account (via MCP client)
        chat_res = client.post(
            "/api/households/hh-demo/chat",
            json={"question": "What time does morning carline open?"},
        )
        assert chat_res.status_code == 200
        assert chat_res.json()["refused"] is False
        assert "7:40" in chat_res.json()["answer"]

    db.close()


def test_ai_mode_uses_gemini_when_key_is_present_and_mock_when_missing(
    monkeypatch,
) -> None:
    monkeypatch.delenv("SCHOOLPOST_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert get_settings().llm_provider == "mock"
    assert isinstance(create_llm_provider(), MockLLMProvider)

    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key-for-provider-selection")
    assert get_settings().llm_provider == "gemini"
    assert isinstance(create_llm_provider(), GeminiLLMProvider)

    app = create_app(db=Database(":memory:"), llm=MockLLMProvider())
    status = TestClient(app).get("/api/status").json()
    assert status["ai_mode"] == "Mock AI"
