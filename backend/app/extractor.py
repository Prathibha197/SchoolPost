from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import TYPE_CHECKING, Optional

from .cleaner import clean_email
from .db import Database
from .llm import LLMProvider, embed_texts_with_fallback
from .models import CleanedEmail, ExtractedItemCandidate, RawEmailInput, SchoolItem
from .rag import chunk_text, compute_content_hash, normalize_topic_key

if TYPE_CHECKING:
    from .vectorstore import VectorStore

WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def resolve_relative_date(expression: Optional[str], anchor: date) -> Optional[str]:
    """
    Resolve relative date expressions against the email's sent date.
    Never guesses vague phrases like 'TBD' or 'soon'.
    """
    if not expression:
        return None
    clean = re.sub(r"\s+", " ", expression.strip().lower())
    if not clean or any(tok in clean for tok in ("tbd", "announce", "determined", "soon", "later")):
        return None

    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", clean):
        return clean

    if clean in ("today", "tonight", "this evening"):
        return anchor.isoformat()
    if clean in ("tomorrow", "tomorrow morning", "tomorrow night", "tomorrow afternoon"):
        return (anchor + timedelta(days=1)).isoformat()

    # Strip time-of-day suffix like "night", "morning", "afternoon", "evening"
    clean_day = re.sub(r"\s+(?:morning|afternoon|evening|night)$", "", clean).strip()
    is_next = clean_day.startswith("next ")
    clean_day = re.sub(r"^(?:this|next)\s+", "", clean_day).strip()

    if clean_day in WEEKDAYS:
        target_wd = WEEKDAYS[clean_day]
        delta = (target_wd - anchor.weekday()) % 7
        if is_next:
            delta = delta + 7 if delta == 0 or target_wd <= anchor.weekday() else delta + 7
        return (anchor + timedelta(days=delta)).isoformat()

    return None


def normalize_item_key(title: str) -> str:
    s = title.strip().lower()
    # Strip common update / forward prefixes iteratively
    while True:
        updated = re.sub(
            r"^(?:re|fwd?|fw|update|reminder|save the date)\s*:\s*",
            "",
            s,
            flags=re.IGNORECASE,
        ).strip()
        if updated == s:
            break
        s = updated
    # Strip parenthetical markers like (Date TBD) or (Updated)
    s = re.sub(r"\s*\((?:date\s*)?tbd\)|\s*\(updated\)", "", s, flags=re.IGNORECASE)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def finalize_candidate(
    candidate: ExtractedItemCandidate,
    cleaned_email: CleanedEmail,
) -> tuple[Optional[str], bool, Optional[str]]:
    anchor = date.fromisoformat(cleaned_email.effective_sent_date)
    due_date = candidate.due_date
    if due_date is None and candidate.date_expression:
        due_date = resolve_relative_date(candidate.date_expression, anchor)

    needs_review = candidate.needs_review
    review_reason = candidate.review_reason

    if due_date is None:
        needs_review = True
        review_reason = "missing_date"
    elif not candidate.grades:
        needs_review = True
        review_reason = review_reason or "unclear_grade"
    elif candidate.review_reason == "image_or_link_only":
        needs_review = True

    return due_date, needs_review, review_reason


def ingest_email(
    db: Database,
    llm: LLMProvider,
    household_id: str,
    raw_email: RawEmailInput,
    today_override: Optional[date] = None,
    owner_parent_id: Optional[str] = None,
    vector_store: Optional["VectorStore"] = None,
) -> list[SchoolItem]:
    """
    Clean an incoming email, extract schema-validated items, merge/override duplicates,
    and persist to SQLite scoped to the household.
    """
    settings = db.get_household_settings(household_id)
    cleaned = clean_email(raw_email, settings.school_timezone)
    content_hash = compute_content_hash(
        cleaned.subject, cleaned.clean_text, cleaned.effective_sent_date
    )
    topic_key = normalize_topic_key(cleaned.subject)

    existing_hash = db.get_email_content_hash(household_id, cleaned.message_id)
    if existing_hash is not None and existing_hash == content_hash:
        # Idempotent sync: unchanged email already extracted and indexed
        return []

    db.save_email(
        household_id=household_id,
        source_message_id=cleaned.message_id,
        sender=cleaned.sender,
        subject=cleaned.subject,
        email_sent_date=cleaned.effective_sent_date,
        effective_sent_at=cleaned.effective_sent_at,
        clean_text=cleaned.clean_text,
        links=cleaned.links,
        owner_parent_id=owner_parent_id,
        content_hash=content_hash,
        topic_key=topic_key,
    )

    if vector_store is not None and cleaned.clean_text:
        chunks = chunk_text(cleaned.clean_text, target_tokens=500, overlap_tokens=80)
        if chunks:
            embeddings, _warn = embed_texts_with_fallback(llm, chunks)
            vector_store.upsert_email_chunks(
                household_id=household_id,
                owner_parent_id=owner_parent_id,
                source_message_id=cleaned.message_id,
                sender=cleaned.sender,
                subject=cleaned.subject,
                email_sent_date=cleaned.effective_sent_date,
                content_hash=content_hash,
                topic_key=topic_key,
                chunks=chunks,
                embeddings=embeddings,
            )

    candidates = llm.extract_items(cleaned, settings.school_timezone)
    affected_ids: list[str] = []
    now_iso = datetime.now(timezone.utc).isoformat()

    for cand in candidates:
        due_date, needs_review, review_reason = finalize_candidate(cand, cleaned)
        norm_key = normalize_item_key(cand.title)

        existing = db.conn.execute(
            "SELECT * FROM items WHERE household_id = ? AND normalized_key = ?",
            (household_id, norm_key),
        ).fetchone()

        if existing:
            item_id = existing["id"]
            existing_sent = existing["email_sent_date"]
            if cleaned.effective_sent_date >= existing_sent:
                prev_due = existing["due_date"]
                note = (
                    f"Updated from email '{cleaned.subject}' "
                    f"(due date {prev_due or 'TBD'} -> {due_date or 'TBD'})."
                )
                merged_grades = cand.grades if cand.grades else json.loads(existing["grades_json"])
                with db.conn:
                    db.conn.execute(
                        """
                        UPDATE items
                        SET title = ?, type = ?, due_date = ?, due_time = ?,
                            event_end_date = ?, grades_json = ?, action_needed = ?,
                            link = COALESCE(?, link), needs_review = ?, review_reason = ?,
                            source_message_id = ?, source_quote = ?, email_sent_date = ?,
                            email_subject = ?, sender = ?, updated_at = ?
                        WHERE id = ? AND household_id = ?
                        """,
                        (
                            re.sub(r"(?i)^update:\s*", "", cand.title).strip(),
                            cand.type,
                            due_date,
                            cand.due_time or existing["due_time"],
                            cand.event_end_date or existing["event_end_date"],
                            json.dumps(merged_grades),
                            cand.action_needed,
                            cand.link,
                            int(needs_review),
                            review_reason,
                            cleaned.message_id,
                            cand.source_quote,
                            cleaned.effective_sent_date,
                            cleaned.subject,
                            cleaned.sender,
                            now_iso,
                            item_id,
                            household_id,
                        ),
                    )
                    db.conn.execute(
                        """
                        INSERT INTO item_history
                            (id, item_id, household_id, changed_at, note, previous_due_date, new_due_date, source_message_id, source_subject)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            str(uuid.uuid4()),
                            item_id,
                            household_id,
                            now_iso,
                            note,
                            prev_due,
                            due_date,
                            cleaned.message_id,
                            cleaned.subject,
                        ),
                    )
            else:
                # Older email arrived out of order: preserve newer state, log history
                with db.conn:
                    db.conn.execute(
                        """
                        INSERT INTO item_history
                            (id, item_id, household_id, changed_at, note, previous_due_date, new_due_date, source_message_id, source_subject)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            str(uuid.uuid4()),
                            item_id,
                            household_id,
                            now_iso,
                            f"Older email '{cleaned.subject}' ({cleaned.effective_sent_date}) preserved in history; newer update kept.",
                            due_date,
                            existing["due_date"],
                            cleaned.message_id,
                            cleaned.subject,
                        ),
                    )
            affected_ids.append(item_id)
        else:
            item_id = str(uuid.uuid4())
            with db.conn:
                db.conn.execute(
                    """
                    INSERT INTO items
                        (id, household_id, owner_parent_id, title, normalized_key, type, due_date, due_time,
                         event_end_date, grades_json, action_needed, link, status,
                         needs_review, review_reason, source_message_id, source_quote,
                         email_sent_date, email_subject, sender, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item_id,
                        household_id,
                        owner_parent_id,
                        cand.title,
                        norm_key,
                        cand.type,
                        due_date,
                        cand.due_time,
                        cand.event_end_date,
                        json.dumps(cand.grades),
                        cand.action_needed,
                        cand.link,
                        int(needs_review),
                        review_reason,
                        cleaned.message_id,
                        cand.source_quote,
                        cleaned.effective_sent_date,
                        cleaned.subject,
                        cleaned.sender,
                        now_iso,
                    ),
                )
            affected_ids.append(item_id)

    all_items = db.list_items(
        household_id, apply_grade_filter=False, today_override=today_override
    )
    return [item for item in all_items if item.id in affected_ids]
