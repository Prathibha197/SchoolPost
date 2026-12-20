from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.crypto import TokenCipher
from app.db import Database
from app.demo_seed import rebuild_vector_index_if_empty
from app.gmail import MockGmailProvider
from app.llm import MockLLMProvider
from app.main import create_app
from app.vectorstore import VectorStore


def test_public_demo_mode_blocks_gmail_and_personal_storage_and_rate_limits_chat(
    tmp_path: Path,
) -> None:
    db = Database(str(tmp_path / "public_demo.db"))
    vstore = VectorStore(str(tmp_path / "chroma"))
    app = create_app(
        db=db,
        llm=MockLLMProvider(),
        gmail=MockGmailProvider(),
        cipher=TokenCipher("test-key"),
        vector_store=vstore,
        auto_seed_demo=True,
        public_demo_mode=True,
        chat_rate_limit_per_hour=3,
    )
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        status = client.get("/api/status").json()
        assert status["public_demo_mode"] is True
        assert status["chat_rate_limit_per_hour"] == 3
        assert status["seeded_emails"] >= 16
        assert status["vector_count"] > 0

        # Real Gmail connect and custom storage endpoints are blocked with 403
        assert (
            client.get("/auth/google/start", params={"household_id": "household-demo"}).status_code
            == 403
        )
        assert (
            client.post(
                "/api/households/household-demo/emails/ingest",
                json={
                    "message_id": "personal-1",
                    "sender": "parent@private.example",
                    "subject": "Private",
                    "sent_at": "2026-12-19T12:00:00Z",
                    "body_text": "Private personal email",
                },
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/households/household-demo/reminders/push-subscribe",
                json={"endpoint": "https://push.example/1", "p256dh": "k", "auth": "a"},
            ).status_code
            == 403
        )

        # Chat works up to rate limit (3 per IP) behind 2 trusted proxy hops (Vercel -> Render)
        # Leftmost spoofed IP is ignored because proxy hops are counted from the right
        headers_ip1 = {"X-Forwarded-For": "1.1.1.1, 203.0.113.10, 10.0.0.2"}
        for _ in range(3):
            res = client.post(
                "/api/households/household-demo/chat",
                json={"question": "What time does morning carline open?"},
                headers=headers_ip1,
            )
            assert res.status_code == 200

        # Changing the spoofed leftmost header cannot bypass 203.0.113.10's limit
        spoof_attempt = client.post(
            "/api/households/household-demo/chat",
            json={"question": "What is due this week?"},
            headers={"X-Forwarded-For": "9.9.9.9, 203.0.113.10, 10.0.0.2"},
        )
        assert spoof_attempt.status_code == 429
        assert "Retry-After" in spoof_attempt.headers

        # A different forwarded client IP through the same proxy gets its own fresh bucket
        other_ip = client.post(
            "/api/households/household-demo/chat",
            json={"question": "What time does morning carline open?"},
            headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.11, 10.0.0.2"},
        )
        assert other_ip.status_code == 200

    db.close()


def test_cold_start_reseeds_demo_data_and_rebuilds_empty_vector_index(
    tmp_path: Path,
) -> None:
    db_path = str(tmp_path / "cold.db")
    chroma_path = str(tmp_path / "cold_chroma")

    t0 = time.perf_counter()
    db = Database(db_path)
    llm = MockLLMProvider()
    vstore = VectorStore(chroma_path)
    app = create_app(
        db=db,
        llm=llm,
        vector_store=vstore,
        auto_seed_demo=True,
        public_demo_mode=True,
    )
    with TestClient(app) as client:
        elapsed_ms = (time.perf_counter() - t0) * 1000
        assert client.get("/health").json() == {"status": "ok"}
        status = client.get("/api/status").json()
        assert status["seeded_emails"] >= 16
        assert status["vector_count"] >= 16
        assert elapsed_ms >= 0

    # Simulate vector index reset while SQLite emails already exist
    fresh_vstore = VectorStore(str(tmp_path / "empty_rebuilt_chroma"))
    assert fresh_vstore.count("household-demo") == 0
    reindexed = rebuild_vector_index_if_empty(db, llm, fresh_vstore, "household-demo")
    assert reindexed >= 16
    assert fresh_vstore.count("household-demo") >= 16
    db.close()
