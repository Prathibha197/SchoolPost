from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.cleaner import clean_email
from app.db import Database, calculate_priority
from app.extractor import ingest_email
from app.llm import MockLLMProvider
from app.main import create_app
from app.models import ExtractedItemCandidate, RawEmailInput


@pytest.fixture()
def db() -> Database:
    database = Database(":memory:")
    database.ensure_household(
        household_id="hh-patel",
        school_name="Maple Grove Elementary",
        child_grade="2",
        school_timezone="America/Chicago",
    )
    yield database
    database.close()


def test_cleaner_strips_tracking_and_footers_and_reads_forwarded_date() -> None:
    raw = RawEmailInput(
        message_id="msg-fwd-1",
        sender="parent@example.com",
        subject="Fwd: Grade 2 Math Quiz",
        sent_at="2026-10-14T15:00:00-05:00",
        html_body="""
        <div>
          <p>Passing this along!</p>
          <p>---------- Forwarded message ---------<br/>
          From: Ms. Rivera &lt;ms.rivera@maplegrove-school.example&gt;<br/>
          Date: Mon, Oct 12, 2026 at 9:14 AM<br/>
          Subject: Grade 2 Math Quiz</p>
          <p>Grade 2 has a fractions quiz Thursday night review packet due.
          <a href="https://maplegrove-school.example/math?utm_source=newsletter&id=42">Practice guide</a></p>
          <img src="https://sendgrid.net/wf/open?upn=abc" width="1" height="1" />
          <p>Unsubscribe from school alerts</p>
          <p>123 School Lane, Footer City</p>
        </div>
        """,
    )
    cleaned = clean_email(raw, "America/Chicago")
    assert cleaned.is_forwarded is True
    assert cleaned.effective_sent_date == "2026-10-12"
    assert "utm_source" not in cleaned.clean_text
    assert "https://maplegrove-school.example/math?id=42" in cleaned.links
    assert "Unsubscribe" not in cleaned.clean_text
    assert "123 School Lane" not in cleaned.clean_text


def test_relative_date_and_forwarded_header_resolution(db: Database) -> None:
    llm = MockLLMProvider()
    # Sent on Monday Oct 12, 2026 in forwarded header (even though outer forward was Oct 14)
    # "Thursday night" must resolve from Monday Oct 12 -> Thursday Oct 15
    raw = RawEmailInput(
        message_id="msg-rel-1",
        sender="ms.rivera@maplegrove-school.example",
        subject="Fwd: Grade 2 Fractions Homework",
        sent_at="2026-10-14T16:00:00-05:00",
        text_body=(
            "---------- Forwarded message ---------\n"
            "From: ms.rivera@maplegrove-school.example\n"
            "Date: Mon, Oct 12, 2026 at 10:00 AM\n"
            "Subject: Grade 2 Fractions Homework\n\n"
            "Grade 2 students should finish the fractions homework by Thursday night at 7:00 PM."
        ),
    )
    items = ingest_email(db, llm, "hh-patel", raw, today_override=date(2026, 10, 12))
    assert len(items) == 1
    assert items[0].due_date == "2026-10-15"
    assert items[0].due_time == "19:00"
    assert items[0].email_sent_date == "2026-10-12"
    assert items[0].priority == "Due soon"


def test_grade_filtering_keeps_matching_all_and_unclear_needs_review(db: Database) -> None:
    fixtures = {
        "msg-g2": [
            ExtractedItemCandidate(
                title="Grade 2 Science Lab",
                type="homework",
                due_date="2026-10-14",
                grades=["2"],
                action_needed="Bring leaf samples.",
                source_quote="Grade 2 students bring leaf samples.",
            )
        ],
        "msg-g5": [
            ExtractedItemCandidate(
                title="Grade 5 Camp Form",
                type="parent_action",
                due_date="2026-10-14",
                grades=["5"],
                action_needed="Sign camp waiver.",
                source_quote="5th grade camp waiver due.",
            )
        ],
        "msg-all": [
            ExtractedItemCandidate(
                title="Book Fair",
                type="event",
                due_date="2026-10-15",
                grades=["All"],
                action_needed="Visit library.",
                source_quote="All grades visit book fair.",
            )
        ],
        "msg-unclear": [
            ExtractedItemCandidate(
                title="Instrument Fitting",
                type="parent_action",
                due_date="2026-10-18",
                grades=[],
                action_needed="Check grade eligibility.",
                source_quote="Instrument fitting at 3:30 PM in Room 104.",
            )
        ],
    }
    llm = MockLLMProvider(fixtures=fixtures)
    for idx, mid in enumerate(["msg-g2", "msg-g5", "msg-all", "msg-unclear"]):
        ingest_email(
            db,
            llm,
            "hh-patel",
            RawEmailInput(
                message_id=mid,
                sender="office@maplegrove-school.example",
                subject=f"Notice {idx}",
                sent_at="2026-10-12T09:00:00-05:00",
                text_body="School notice",
            ),
        )

    visible = db.list_items("hh-patel", apply_grade_filter=True, today_override=date(2026, 10, 12))
    titles = {i.title for i in visible}
    assert "Grade 2 Science Lab" in titles
    assert "Book Fair" in titles
    assert "Instrument Fitting" in titles  # unclear grade shown for review, not hidden
    assert "Grade 5 Camp Form" not in titles
    unclear_item = next(i for i in visible if i.title == "Instrument Fitting")
    assert unclear_item.needs_review is True
    assert unclear_item.review_reason == "unclear_grade"


def test_changed_date_overrides_tbd_and_preserves_history(db: Database) -> None:
    fixtures = {
        "msg-bee-1": [
            ExtractedItemCandidate(
                title="School Spelling Bee",
                type="event",
                date_expression="TBD",
                due_date=None,
                grades=["2"],
                action_needed="Date to be announced soon.",
                source_quote="School Spelling Bee date is TBD.",
            )
        ],
        "msg-bee-2": [
            ExtractedItemCandidate(
                title="Update: School Spelling Bee",
                type="event",
                due_date="2026-10-20",
                due_time="18:00",
                grades=["2"],
                action_needed="Check in at the library at 5:45 PM.",
                source_quote="Update: School Spelling Bee is scheduled for 2026-10-20 at 6:00 PM.",
            )
        ],
    }
    llm = MockLLMProvider(fixtures=fixtures)

    first = ingest_email(
        db,
        llm,
        "hh-patel",
        RawEmailInput(
            message_id="msg-bee-1",
            sender="office@maplegrove-school.example",
            subject="Save the date: School Spelling Bee",
            sent_at="2026-10-10T09:00:00-05:00",
            text_body="School Spelling Bee date is TBD.",
        ),
        today_override=date(2026, 10, 12),
    )
    assert first[0].due_date is None
    assert first[0].needs_review is True
    assert first[0].review_reason == "missing_date"

    # Re-ingesting the same message creates zero duplicates
    dup = ingest_email(
        db,
        llm,
        "hh-patel",
        RawEmailInput(
            message_id="msg-bee-1",
            sender="office@maplegrove-school.example",
            subject="Save the date: School Spelling Bee",
            sent_at="2026-10-10T09:00:00-05:00",
            text_body="School Spelling Bee date is TBD.",
        ),
    )
    assert dup == []

    # Newer email updates TBD -> 2026-10-20 and preserves history
    ingest_email(
        db,
        llm,
        "hh-patel",
        RawEmailInput(
            message_id="msg-bee-2",
            sender="office@maplegrove-school.example",
            subject="Update: School Spelling Bee",
            sent_at="2026-10-11T11:00:00-05:00",
            text_body="Update: School Spelling Bee is scheduled for 2026-10-20 at 6:00 PM.",
        ),
        today_override=date(2026, 10, 12),
    )

    items = db.list_items("hh-patel", today_override=date(2026, 10, 12))
    assert len(items) == 1
    assert items[0].due_date == "2026-10-20"
    assert items[0].due_time == "18:00"
    assert items[0].needs_review is False
    assert len(items[0].history) == 1
    assert items[0].history[0].previous_due_date is None
    assert items[0].history[0].new_due_date == "2026-10-20"


def test_image_only_and_priority_calculation_and_household_isolation(db: Database) -> None:
    db.ensure_household("hh-other", child_grade="2")

    assert calculate_priority("2026-10-10", today_override=date(2026, 10, 12)) == "Overdue"
    assert calculate_priority("2026-10-12", today_override=date(2026, 10, 12)) == "Due soon"
    assert calculate_priority("2026-10-15", today_override=date(2026, 10, 12)) == "Due soon"
    assert calculate_priority("2026-10-16", today_override=date(2026, 10, 12)) == "Upcoming"

    llm = MockLLMProvider()
    raw = RawEmailInput(
        message_id="msg-flyer-1",
        sender="office@maplegrove-school.example",
        subject="Hot lunch menu flyer",
        sent_at="2026-10-12T08:00:00-05:00",
        html_body='<p>All grades: See the attached flyer for lunch deadlines on 2026-10-16.</p><img src="https://maplegrove-school.example/flyer.png" alt="Lunch Flyer" />',
        has_image_attachments=True,
    )
    items = ingest_email(db, llm, "hh-patel", raw, today_override=date(2026, 10, 12))
    assert len(items) == 1
    assert items[0].needs_review is True
    assert items[0].review_reason == "image_or_link_only"

    # Household isolation: hh-other cannot see hh-patel's items
    assert db.list_items("hh-other") == []

    # FastAPI endpoint check
    client = TestClient(create_app(db=db, llm=llm))
    assert client.get("/health").json() == {"status": "ok"}
    assert len(client.get("/api/households/hh-patel/items").json()) == 1
    assert client.get("/api/households/hh-other/items").json() == []
