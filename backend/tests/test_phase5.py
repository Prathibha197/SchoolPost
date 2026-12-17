from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from app.db import Database
from app.llm import MockLLMProvider
from app.main import create_app
from app.reminders import build_daily_reminder


def test_demo_seed_done_toggle_emails_and_daily_reminders() -> None:
    db = Database(":memory:")
    db.ensure_household("hh-demo", child_grade="2", school_timezone="America/Chicago")
    app = create_app(db=db, llm=MockLLMProvider())
    client = TestClient(app)

    # Seeding twice is idempotent
    r1 = client.post("/api/households/hh-demo/demo/seed")
    assert r1.status_code == 200
    assert r1.json()["ingested_emails"] > 0

    r2 = client.post("/api/households/hh-demo/demo/seed")
    assert r2.status_code == 200
    assert r2.json()["ingested_emails"] == 0

    # Policy email stored in emails list without creating a fake priority item
    emails = client.get("/api/households/hh-demo/emails").json()
    subjects = {e["subject"] for e in emails}
    assert "Friday spirit wear guidelines" in subjects

    items = client.get("/api/households/hh-demo/items").json()
    assert not any("spirit wear" in i["title"].lower() for i in items)
    assert any(i["priority"] == "Overdue" for i in items)
    assert any(i["priority"] == "Due soon" for i in items)
    assert any(i["needs_review"] is True for i in items)

    # Spelling Bee update history preserved from demo seed
    bee = next(i for i in items if "Spelling Bee" in i["title"])
    assert len(bee["history"]) == 1
    assert bee["due_date"] is not None

    # Mark overdue item Done -> leaves open list and daily reminder digest
    overdue_item = next(i for i in items if i["priority"] == "Overdue")
    patch = client.patch(
        f"/api/households/hh-demo/items/{overdue_item['id']}",
        json={"status": "done"},
    )
    assert patch.status_code == 200
    assert patch.json()["status"] == "done"

    open_items = client.get("/api/households/hh-demo/items", params={"status": "open"}).json()
    assert all(i["id"] != overdue_item["id"] for i in open_items)

    digest = client.get("/api/households/hh-demo/reminders/preview").json()
    assert digest["overdue_count"] == 0
    assert digest["due_soon_count"] >= 1
    assert digest["needs_review_count"] >= 1
    assert overdue_item["title"] not in digest["summary_text"]

    # Deterministic reminder helper with explicit today_override
    built = build_daily_reminder(db, "hh-demo", today_override=date.today())
    assert built.scheduled_time == "18:00"
    db.close()
