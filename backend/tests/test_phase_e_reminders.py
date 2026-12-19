from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.crypto import TokenCipher
from app.db import Database
from app.demo_seed import seed_demo_household
from app.gmail import MockGmailProvider
from app.llm import MockLLMProvider
from app.main import create_app
from app.models import HouseholdSettingsModel, RawEmailInput
from app.reminders import build_short_push_payload, run_scheduled_reminders_tick, send_household_reminder
from app.vectorstore import VectorStore
from scripts.generate_vapid import generate_vapid_keys


def _cfg(db_path: str, outbox_path: str, pub: str = "", priv: str = "") -> Settings:
    return Settings(
        db_path=db_path,
        chroma_path=":memory:",
        default_timezone="America/Chicago",
        llm_provider="mock",
        gemini_api_key="",
        gemini_model="gemini-2.5-flash",
        gemini_embedding_model="gemini-embedding-001",
        encryption_key="test-key",
        google_client_id="",
        google_client_secret="",
        google_redirect_uri="http://localhost:8000/auth/google/callback",
        frontend_url="http://localhost:3000",
        vapid_public_key=pub,
        vapid_private_key=priv,
        vapid_subject="mailto:reminders@example.com",
        smtp_host="",
        smtp_port=587,
        smtp_user="",
        smtp_password="",
        smtp_from="",
        outbox_path=outbox_path,
    )


def test_daily_scheduler_fake_clock_once_per_day_survives_restart_and_skips_when_empty(
    tmp_path: Path,
) -> None:
    db_path = str(tmp_path / "sched.db")
    outbox = str(tmp_path / "reminder_outbox.jsonl")
    cfg = _cfg(db_path, outbox)

    db = Database(db_path)
    db.ensure_household("hh-sched", child_grade="2", school_timezone="America/Chicago")
    db.update_household_settings(
        HouseholdSettingsModel(
            household_id="hh-sched",
            child_grade="2",
            school_timezone="America/Chicago",
            reminder_enabled=True,
            reminder_time="18:00",
            senders=["maplegrove-school.example"],
        )
    )
    # Empty household with nothing due -> scheduler tick skips sending
    # 2026-10-12 18:05 CDT (UTC-5) = 23:05 UTC
    at_1805_cdt = datetime(2026, 10, 12, 23, 5, tzinfo=timezone.utc)
    skipped = run_scheduled_reminders_tick(db, cfg, now_utc=at_1805_cdt)
    assert len(skipped) == 1
    assert skipped[0].sent is False
    assert skipped[0].skipped_reason == "nothing_due"
    assert not Path(outbox).exists()

    # Add an item due within 3 days
    from app.extractor import ingest_email

    ingest_email(
        db,
        MockLLMProvider(),
        "hh-sched",
        RawEmailInput(
            message_id="sched-msg-1",
            sender="ms.rivera@maplegrove-school.example",
            subject="Grade 2 math worksheet",
            sent_at="2026-10-12T09:00:00-05:00",
            text_body="Grade 2 students turn in math worksheet on 2026-10-13 at 8:30 AM.",
        ),
    )

    # Before reminder_time (17:55 CDT = 22:55 UTC) -> does NOT send
    before_1800 = datetime(2026, 10, 12, 22, 55, tzinfo=timezone.utc)
    assert run_scheduled_reminders_tick(db, cfg, now_utc=before_1800) == []

    # At 18:05 CDT -> sends ONCE (email outbox labelled "saved locally, not sent")
    first_send = run_scheduled_reminders_tick(db, cfg, now_utc=at_1805_cdt)
    assert len(first_send) == 1
    assert first_send[0].sent is True
    assert first_send[0].deliveries[0].channel == "email_outbox_local"
    assert first_send[0].deliveries[0].status == "saved locally, not sent"
    assert Path(outbox).exists()
    assert len(Path(outbox).read_text(encoding="utf-8").splitlines()) == 1

    # Calling again on the same day -> skipped ("already_sent_today")
    second_same_day = run_scheduled_reminders_tick(db, cfg, now_utc=at_1805_cdt)
    assert second_same_day[0].sent is False
    assert second_same_day[0].skipped_reason == "already_sent_today"

    # Simulate backend restart by opening a brand new Database instance on the same SQLite file
    db.close()
    restarted_db = Database(db_path)
    after_restart = run_scheduled_reminders_tick(restarted_db, cfg, now_utc=at_1805_cdt)
    assert after_restart[0].sent is False
    assert after_restart[0].skipped_reason == "already_sent_today"
    assert len(Path(outbox).read_text(encoding="utf-8").splitlines()) == 1

    # Next day (2026-10-13 18:05 CDT) -> sends once for the new day
    next_day = datetime(2026, 10, 13, 23, 5, tzinfo=timezone.utc)
    day2 = run_scheduled_reminders_tick(restarted_db, cfg, now_utc=next_day)
    assert day2[0].sent is True
    assert len(Path(outbox).read_text(encoding="utf-8").splitlines()) == 2
    restarted_db.close()


def test_vapid_generation_privacy_push_payload_and_expired_signin_keeps_items(
    tmp_path: Path,
) -> None:
    pub, priv = generate_vapid_keys()
    assert len(pub) > 40 and len(priv) > 30

    db_path = str(tmp_path / "push.db")
    outbox = str(tmp_path / "outbox.jsonl")
    cfg = _cfg(db_path, outbox, pub=pub, priv=priv)

    db = Database(db_path)
    db.ensure_household("hh-push", child_grade="2", school_timezone="America/Chicago")
    seed_demo_household(db, MockLLMProvider(), "hh-push")

    # Privacy check: push payload contains ONLY counts and first item title (not full list)
    from app.reminders import build_daily_reminder

    digest = build_daily_reminder(db, "hh-push")
    p_title, p_body = build_short_push_payload(digest)
    assert "need attention" in p_title
    assert "Next:" in p_body
    # Full multi-line summary is NOT leaked into push notification body
    assert "\n" not in p_body

    # Web Push send test via injected sender
    db.save_push_subscription("hh-push", "https://push.example/sub1", "p256", "auth")
    sent_payloads: list[str] = []

    def fake_push(_sub, payload_json, _cfg):
        sent_payloads.append(payload_json)

    res = send_household_reminder(db, cfg, "hh-push", push_sender=fake_push)
    assert res.sent is True
    assert res.deliveries[0].channel == "web_push"
    assert res.deliveries[0].status == "sent"
    assert len(sent_payloads) == 1
    parsed = json.loads(sent_payloads[0])
    assert parsed["title"] == p_title
    assert parsed["body"] == p_body

    # Expired sign-in (401) sets auth_expired=True while already-synced items stay visible
    gmail = MockGmailProvider()
    cipher = TokenCipher("test-key")
    app = create_app(
        db=db,
        llm=MockLLMProvider(),
        gmail=gmail,
        cipher=cipher,
        vector_store=VectorStore(str(tmp_path / "chroma")),
    )
    with TestClient(app) as client:
        state = client.get("/auth/google/start", params={"household_id": "hh-push"}).json()["state"]
        parent = client.get("/auth/google/callback", params={"code": "ok", "state": state}).json()

        # Simulate 401 on refresh
        gmail.expired_tokens.add("mock-access-ok")
        gmail.fail_refresh = True
        sync_res = client.post(f"/api/households/hh-push/parents/{parent['id']}/sync")
        assert sync_res.status_code == 401

        parents_after = client.get("/api/households/hh-push/parents").json()
        assert parents_after[0]["auth_expired"] is True

        # Items remain intact and visible despite expired token
        items_after = client.get("/api/households/hh-push/items").json()
        assert len(items_after) >= 5

    db.close()
