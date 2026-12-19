from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.crypto import TokenCipher
from app.db import Database
from app.gmail import MockGmailProvider
from app.llm import MockLLMProvider
from app.main import create_app
from app.models import HouseholdSettingsModel
from app.vectorstore import VectorStore


def test_clean_empty_household_states_and_error_handling(tmp_path: Path) -> None:
    db = Database(str(tmp_path / "phase7.db"))
    db.ensure_household("hh-clean", child_grade="2", school_timezone="America/Chicago")
    gmail = MockGmailProvider(messages=[])
    cipher = TokenCipher("test-secret-key")
    app = create_app(
        db=db,
        llm=MockLLMProvider(),
        gmail=gmail,
        cipher=cipher,
        vector_store=VectorStore(str(tmp_path / "chroma")),
    )
    with TestClient(app) as client:
        # Empty state: no items, no emails, no parents, reminder says all caught up
        assert client.get("/api/households/hh-clean/items").json() == []
        assert client.get("/api/households/hh-clean/emails").json() == []
        assert client.get("/api/households/hh-clean/parents").json() == []

        digest = client.get("/api/households/hh-clean/reminders/preview").json()
        assert digest["overdue_count"] == 0
        assert "All caught up" in digest["summary_text"]

        # Chat on empty inbox cleanly refuses
        chat = client.post(
            "/api/households/hh-clean/chat",
            json={"question": "What homework is due tomorrow?"},
        ).json()
        assert chat["refused"] is True
        assert chat["sources"] == []

        # Invalid OAuth state returns 400
        bad_cb = client.get(
            "/auth/google/callback",
            params={"code": "abc", "state": "nonexistent-state"},
        )
        assert bad_cb.status_code == 400

        # Connect parent with empty school senders -> sync returns 0 without crashing
        state = client.get("/auth/google/start", params={"household_id": "hh-clean"}).json()["state"]
        parent_id = client.get(
            "/auth/google/callback", params={"code": "ok", "state": state}
        ).json()["id"]

        client.put(
            "/api/households/hh-clean/settings",
            json=HouseholdSettingsModel(
                household_id="hh-clean",
                senders=[],
            ).model_dump(),
        )
        sync_empty = client.post(f"/api/households/hh-clean/parents/{parent_id}/sync")
        assert sync_empty.status_code == 200
        assert sync_empty.json()["synced_emails"] == 0

        # Corrupted stored token returns 401 auth_expired instead of 500
        db.update_parent_tokens("hh-clean", parent_id, "not-valid-fernet-ciphertext")
        sync_corrupt = client.post(f"/api/households/hh-clean/parents/{parent_id}/sync")
        assert sync_corrupt.status_code == 401
        assert "auth_expired" in sync_corrupt.json()["detail"]

    db.close()
