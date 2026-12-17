from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.crypto import TokenCipher
from app.db import Database
from app.gmail import GMAIL_READONLY_SCOPE, MockGmailProvider
from app.llm import MockLLMProvider
from app.main import create_app
from app.models import HouseholdSettingsModel, RawEmailInput


@pytest.fixture()
def setup_app():
    db = Database(":memory:")
    db.ensure_household(
        household_id="hh-patel",
        school_name="Maple Grove Elementary",
        child_grade="2",
        school_timezone="America/Chicago",
    )
    db.update_household_settings(
        HouseholdSettingsModel(
            household_id="hh-patel",
            school_name="Maple Grove Elementary",
            child_grade="2",
            school_timezone="America/Chicago",
            parent_timezone="America/Chicago",
            reminder_enabled=True,
            reminder_time="18:00",
            senders=["maplegrove-school.example"],
        )
    )
    db.ensure_household(household_id="hh-other", child_grade="2")

    sample_messages = [
        RawEmailInput(
            message_id="gmail-msg-1",
            sender="office@maplegrove-school.example",
            subject="Grade 2 Science Quiz",
            sent_at="2026-10-12T09:00:00-05:00",
            text_body="Grade 2 has a science quiz on 2026-10-16 at 9:00 AM.",
        ),
        RawEmailInput(
            message_id="gmail-msg-spam",
            sender="promo@unrelated-store.example",
            subject="Weekend Sale 50% off",
            sent_at="2026-10-12T10:00:00-05:00",
            text_body="Buy shoes this Friday!",
        ),
    ]
    gmail = MockGmailProvider(messages=sample_messages)
    cipher = TokenCipher(Fernet.generate_key().decode("utf-8"))
    app = create_app(db=db, llm=MockLLMProvider(), gmail=gmail, cipher=cipher)
    client = TestClient(app)
    yield client, db, gmail
    db.close()


def test_oauth_readonly_scope_and_encrypted_token_storage(setup_app) -> None:
    client, db, _ = setup_app

    start = client.get("/auth/google/start", params={"household_id": "hh-patel"})
    assert start.status_code == 200
    body = start.json()
    assert body["scope"] == GMAIL_READONLY_SCOPE
    assert GMAIL_READONLY_SCOPE in body["auth_url"]

    # Reject non-readonly / bad scope
    bad = client.get(
        "/auth/google/callback",
        params={"code": "bad_scope", "state": body["state"]},
    )
    assert bad.status_code == 403

    # Re-issue valid state and connect
    state2 = client.get("/auth/google/start", params={"household_id": "hh-patel"}).json()["state"]
    cb = client.get("/auth/google/callback", params={"code": "valid123", "state": state2})
    assert cb.status_code == 200
    parent = cb.json()
    assert parent["connected"] is True
    assert "access_token" not in parent

    # Stored token in SQLite must be encrypted (never plaintext)
    row = db.get_parent_row("hh-patel", parent["id"])
    assert row["encrypted_token"] is not None
    assert "mock-access-valid123" not in row["encrypted_token"]
    assert "mock-refresh-valid123" not in row["encrypted_token"]


def test_gmail_sync_filters_senders_and_syncing_twice_creates_no_duplicates(setup_app) -> None:
    client, db, _ = setup_app
    state = client.get("/auth/google/start", params={"household_id": "hh-patel"}).json()["state"]
    parent_id = client.get(
        "/auth/google/callback", params={"code": "sync1", "state": state}
    ).json()["id"]

    # First sync: fetches school email, ignores promo email
    res1 = client.post(f"/api/households/hh-patel/parents/{parent_id}/sync")
    assert res1.status_code == 200
    assert res1.json()["synced_emails"] == 1
    assert res1.json()["skipped_duplicates"] == 0
    assert res1.json()["items_affected"] == 1

    # Second sync: zero duplicates created
    res2 = client.post(f"/api/households/hh-patel/parents/{parent_id}/sync")
    assert res2.status_code == 200
    assert res2.json()["synced_emails"] == 0
    assert res2.json()["skipped_duplicates"] == 1
    assert res2.json()["items_affected"] == 0

    items = db.list_items("hh-patel")
    assert len(items) == 1
    assert items[0].title == "Grade 2 Science Quiz"


def test_token_refresh_and_auth_expired_error(setup_app) -> None:
    client, _, gmail = setup_app
    state = client.get("/auth/google/start", params={"household_id": "hh-patel"}).json()["state"]
    parent_id = client.get(
        "/auth/google/callback", params={"code": "exp1", "state": state}
    ).json()["id"]

    # Expire initial access token -> refresh succeeds automatically
    gmail.expired_tokens.add("mock-access-exp1")
    res_ok = client.post(f"/api/households/hh-patel/parents/{parent_id}/sync")
    assert res_ok.status_code == 200
    assert res_ok.json()["synced_emails"] == 1

    # Expire refreshed token AND fail refresh -> 401 auth_expired
    gmail.expired_tokens.add("mock-refreshed-access")
    gmail.fail_refresh = True
    res_exp = client.post(f"/api/households/hh-patel/parents/{parent_id}/sync")
    assert res_exp.status_code == 401
    assert "auth_expired" in res_exp.json()["detail"]


def test_household_isolation_and_disconnect_deletes_parent_data(setup_app) -> None:
    client, db, gmail = setup_app
    state = client.get("/auth/google/start", params={"household_id": "hh-patel"}).json()["state"]
    parent_id = client.get(
        "/auth/google/callback", params={"code": "disc1", "state": state}
    ).json()["id"]

    client.post(f"/api/households/hh-patel/parents/{parent_id}/sync")
    assert len(db.list_items("hh-patel")) == 1

    # Another household cannot sync or disconnect hh-patel's parent
    assert (
        client.post(f"/api/households/hh-other/parents/{parent_id}/sync").status_code
        == 404
    )
    assert (
        client.post(
            f"/api/households/hh-other/parents/{parent_id}/disconnect"
        ).status_code
        == 404
    )

    # Disconnect revokes token and deletes all of that parent's stored data
    disc = client.post(f"/api/households/hh-patel/parents/{parent_id}/disconnect")
    assert disc.status_code == 200
    assert disc.json() == {"disconnected": True}
    assert "mock-refresh-disc1" in gmail.revoked_tokens
    assert db.list_parents("hh-patel") == []
    assert db.list_items("hh-patel") == []
    assert db.email_exists("hh-patel", "gmail-msg-1") is False
