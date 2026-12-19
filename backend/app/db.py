from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from .models import (
    EmailSummary,
    HouseholdSettingsModel,
    ItemHistoryEntry,
    ItemStatus,
    ItemUpdateRequest,
    ParentPublic,
    PriorityGroup,
    SchoolItem,
)


def calculate_priority(
    due_date: Optional[str],
    school_timezone: str = "America/Chicago",
    today_override: Optional[date] = None,
) -> Optional[PriorityGroup]:
    """Priority is calculated strictly in code, never by the LLM."""
    if not due_date:
        return None
    today = today_override or datetime.now(ZoneInfo(school_timezone)).date()
    target = date.fromisoformat(due_date)
    diff = (target - today).days
    if diff < 0:
        return "Overdue"
    if diff <= 3:
        return "Due soon"
    return "Upcoming"


def item_matches_grade(item: SchoolItem, child_grade: str) -> bool:
    if "All" in item.grades or child_grade in item.grades:
        return True
    if not item.grades and item.needs_review:
        return True
    return False


class Database:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS households (
                id TEXT PRIMARY KEY,
                school_name TEXT NOT NULL DEFAULT 'Maple Grove Elementary',
                child_grade TEXT NOT NULL DEFAULT '2',
                school_timezone TEXT NOT NULL DEFAULT 'America/Chicago',
                parent_timezone TEXT NOT NULL DEFAULT 'America/Chicago',
                reminder_enabled INTEGER NOT NULL DEFAULT 1,
                reminder_time TEXT NOT NULL DEFAULT '18:00',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS parents (
                id TEXT PRIMARY KEY,
                household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                encrypted_token TEXT,
                token_expires_at TEXT,
                last_synced_at TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(household_id, email)
            );

            CREATE TABLE IF NOT EXISTS oauth_states (
                state TEXT PRIMARY KEY,
                household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS school_senders (
                id TEXT PRIMARY KEY,
                household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
                pattern TEXT NOT NULL,
                UNIQUE(household_id, pattern)
            );

            CREATE TABLE IF NOT EXISTS emails (
                id TEXT PRIMARY KEY,
                household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
                owner_parent_id TEXT REFERENCES parents(id) ON DELETE CASCADE,
                source_message_id TEXT NOT NULL,
                sender TEXT NOT NULL,
                subject TEXT NOT NULL,
                email_sent_date TEXT NOT NULL,
                effective_sent_at TEXT NOT NULL,
                clean_text TEXT NOT NULL,
                links_json TEXT NOT NULL DEFAULT '[]',
                content_hash TEXT NOT NULL DEFAULT '',
                topic_key TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE(household_id, source_message_id)
            );

            CREATE TABLE IF NOT EXISTS items (
                id TEXT PRIMARY KEY,
                household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
                owner_parent_id TEXT REFERENCES parents(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                normalized_key TEXT NOT NULL,
                type TEXT NOT NULL,
                due_date TEXT,
                due_time TEXT,
                event_end_date TEXT,
                grades_json TEXT NOT NULL,
                action_needed TEXT NOT NULL,
                link TEXT,
                status TEXT NOT NULL DEFAULT 'open',
                needs_review INTEGER NOT NULL DEFAULT 0,
                review_reason TEXT,
                source_message_id TEXT NOT NULL,
                source_quote TEXT NOT NULL,
                email_sent_date TEXT NOT NULL,
                email_subject TEXT NOT NULL,
                sender TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_items_household_key
                ON items(household_id, normalized_key);

            CREATE TABLE IF NOT EXISTS item_history (
                id TEXT PRIMARY KEY,
                item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
                changed_at TEXT NOT NULL,
                note TEXT NOT NULL,
                previous_due_date TEXT,
                new_due_date TEXT,
                source_message_id TEXT NOT NULL,
                source_subject TEXT NOT NULL
            );
            """
        )
        self.conn.commit()
        self._ensure_column("emails", "owner_parent_id", "TEXT")
        self._ensure_column("emails", "content_hash", "TEXT NOT NULL DEFAULT ''")
        self._ensure_column("emails", "topic_key", "TEXT NOT NULL DEFAULT ''")
        self._ensure_column("items", "owner_parent_id", "TEXT")

    def _ensure_column(self, table: str, column: str, definition: str) -> None:
        cols = {
            r["name"]
            for r in self.conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if column not in cols:
            self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def ensure_household(
        self,
        household_id: str = "household-demo",
        school_name: str = "Maple Grove Elementary",
        child_grade: str = "2",
        school_timezone: str = "America/Chicago",
    ) -> HouseholdSettingsModel:
        row = self.conn.execute(
            "SELECT * FROM households WHERE id = ?", (household_id,)
        ).fetchone()
        if not row:
            now = datetime.now(timezone.utc).isoformat()
            self.conn.execute(
                """
                INSERT INTO households
                    (id, school_name, child_grade, school_timezone, parent_timezone, reminder_enabled, reminder_time, created_at)
                VALUES (?, ?, ?, ?, ?, 1, '18:00', ?)
                """,
                (household_id, school_name, child_grade, school_timezone, school_timezone, now),
            )
            self.conn.commit()
        return self.get_household_settings(household_id)

    def get_household_settings(self, household_id: str) -> HouseholdSettingsModel:
        row = self.conn.execute(
            "SELECT * FROM households WHERE id = ?", (household_id,)
        ).fetchone()
        if not row:
            raise KeyError(f"Unknown household: {household_id}")
        senders = [
            r["pattern"]
            for r in self.conn.execute(
                "SELECT pattern FROM school_senders WHERE household_id = ? ORDER BY pattern",
                (household_id,),
            ).fetchall()
        ]
        return HouseholdSettingsModel(
            household_id=row["id"],
            school_name=row["school_name"],
            child_grade=row["child_grade"],
            school_timezone=row["school_timezone"],
            parent_timezone=row["parent_timezone"],
            reminder_enabled=bool(row["reminder_enabled"]),
            reminder_time=row["reminder_time"],
            senders=senders,
        )

    def update_household_settings(
        self, settings: HouseholdSettingsModel
    ) -> HouseholdSettingsModel:
        with self.conn:
            self.conn.execute(
                """
                UPDATE households
                SET school_name = ?, child_grade = ?, school_timezone = ?,
                    parent_timezone = ?, reminder_enabled = ?, reminder_time = ?
                WHERE id = ?
                """,
                (
                    settings.school_name,
                    settings.child_grade,
                    settings.school_timezone,
                    settings.parent_timezone,
                    int(settings.reminder_enabled),
                    settings.reminder_time,
                    settings.household_id,
                ),
            )
            self.conn.execute(
                "DELETE FROM school_senders WHERE household_id = ?",
                (settings.household_id,),
            )
            for pattern in settings.senders:
                clean = pattern.strip().lower()
                if clean:
                    self.conn.execute(
                        "INSERT OR IGNORE INTO school_senders (id, household_id, pattern) VALUES (?, ?, ?)",
                        (str(uuid.uuid4()), settings.household_id, clean),
                    )
        return self.get_household_settings(settings.household_id)

    def email_exists(self, household_id: str, source_message_id: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM emails WHERE household_id = ? AND source_message_id = ?",
            (household_id, source_message_id),
        ).fetchone()
        return row is not None

    def get_email_content_hash(
        self, household_id: str, source_message_id: str
    ) -> Optional[str]:
        row = self.conn.execute(
            "SELECT content_hash FROM emails WHERE household_id = ? AND source_message_id = ?",
            (household_id, source_message_id),
        ).fetchone()
        return str(row["content_hash"]) if row else None

    def save_email(
        self,
        household_id: str,
        source_message_id: str,
        sender: str,
        subject: str,
        email_sent_date: str,
        effective_sent_at: str,
        clean_text: str,
        links: list[str],
        owner_parent_id: Optional[str] = None,
        content_hash: str = "",
        topic_key: str = "",
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO emails
                    (id, household_id, owner_parent_id, source_message_id, sender, subject,
                     email_sent_date, effective_sent_at, clean_text, links_json,
                     content_hash, topic_key, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(household_id, source_message_id) DO UPDATE SET
                    sender = excluded.sender,
                    subject = excluded.subject,
                    email_sent_date = excluded.email_sent_date,
                    effective_sent_at = excluded.effective_sent_at,
                    clean_text = excluded.clean_text,
                    links_json = excluded.links_json,
                    content_hash = excluded.content_hash,
                    topic_key = excluded.topic_key
                """,
                (
                    str(uuid.uuid4()),
                    household_id,
                    owner_parent_id,
                    source_message_id,
                    sender,
                    subject,
                    email_sent_date,
                    effective_sent_at,
                    clean_text,
                    json.dumps(links),
                    content_hash,
                    topic_key,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def create_oauth_state(self, state: str, household_id: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO oauth_states (state, household_id, created_at) VALUES (?, ?, ?)",
                (state, household_id, datetime.now(timezone.utc).isoformat()),
            )

    def consume_oauth_state(self, state: str) -> Optional[str]:
        row = self.conn.execute(
            "SELECT household_id FROM oauth_states WHERE state = ?", (state,)
        ).fetchone()
        if not row:
            return None
        with self.conn:
            self.conn.execute("DELETE FROM oauth_states WHERE state = ?", (state,))
        return str(row["household_id"])

    def upsert_parent(
        self,
        household_id: str,
        name: str,
        email: str,
        encrypted_token: Optional[str],
        token_expires_at: Optional[str] = None,
    ) -> ParentPublic:
        clean_email = email.strip().lower()
        existing = self.conn.execute(
            "SELECT id FROM parents WHERE household_id = ? AND email = ?",
            (household_id, clean_email),
        ).fetchone()
        now = datetime.now(timezone.utc).isoformat()
        if existing:
            parent_id = existing["id"]
            with self.conn:
                self.conn.execute(
                    """
                    UPDATE parents
                    SET name = ?, encrypted_token = ?, token_expires_at = ?
                    WHERE id = ? AND household_id = ?
                    """,
                    (name, encrypted_token, token_expires_at, parent_id, household_id),
                )
        else:
            parent_id = str(uuid.uuid4())
            with self.conn:
                self.conn.execute(
                    """
                    INSERT INTO parents
                        (id, household_id, name, email, encrypted_token, token_expires_at, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        parent_id,
                        household_id,
                        name,
                        clean_email,
                        encrypted_token,
                        token_expires_at,
                        now,
                    ),
                )
        row = self.get_parent_row(household_id, parent_id)
        return ParentPublic(
            id=row["id"],
            household_id=row["household_id"],
            name=row["name"],
            email=row["email"],
            connected=bool(row["encrypted_token"]),
            last_synced_at=row["last_synced_at"],
        )

    def get_parent_row(self, household_id: str, parent_id: str) -> sqlite3.Row:
        row = self.conn.execute(
            "SELECT * FROM parents WHERE id = ? AND household_id = ?",
            (parent_id, household_id),
        ).fetchone()
        if not row:
            raise KeyError(f"Parent {parent_id} not found for household {household_id}")
        return row

    def list_parents(self, household_id: str) -> list[ParentPublic]:
        rows = self.conn.execute(
            "SELECT * FROM parents WHERE household_id = ? ORDER BY created_at ASC",
            (household_id,),
        ).fetchall()
        return [
            ParentPublic(
                id=r["id"],
                household_id=r["household_id"],
                name=r["name"],
                email=r["email"],
                connected=bool(r["encrypted_token"]),
                last_synced_at=r["last_synced_at"],
            )
            for r in rows
        ]

    def update_parent_tokens(
        self,
        household_id: str,
        parent_id: str,
        encrypted_token: str,
        token_expires_at: Optional[str] = None,
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                UPDATE parents
                SET encrypted_token = ?, token_expires_at = ?
                WHERE id = ? AND household_id = ?
                """,
                (encrypted_token, token_expires_at, parent_id, household_id),
            )

    def mark_parent_synced(self, household_id: str, parent_id: str, synced_at: str) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE parents SET last_synced_at = ? WHERE id = ? AND household_id = ?",
                (synced_at, parent_id, household_id),
            )

    def delete_parent_data(self, household_id: str, parent_id: str) -> None:
        """Delete a parent's stored tokens, synced emails, items, and account record."""
        self.get_parent_row(household_id, parent_id)
        with self.conn:
            self.conn.execute(
                "DELETE FROM items WHERE household_id = ? AND owner_parent_id = ?",
                (household_id, parent_id),
            )
            self.conn.execute(
                "DELETE FROM emails WHERE household_id = ? AND owner_parent_id = ?",
                (household_id, parent_id),
            )
            self.conn.execute(
                "DELETE FROM parents WHERE household_id = ? AND id = ?",
                (household_id, parent_id),
            )

    def list_emails(self, household_id: str, limit: int = 50) -> list[EmailSummary]:
        rows = self.conn.execute(
            """
            SELECT id, source_message_id, sender, subject, email_sent_date, clean_text, links_json, content_hash, topic_key
            FROM emails
            WHERE household_id = ?
            ORDER BY email_sent_date DESC, created_at DESC
            LIMIT ?
            """,
            (household_id, limit),
        ).fetchall()
        return [
            EmailSummary(
                id=r["id"],
                source_message_id=r["source_message_id"],
                sender=r["sender"],
                subject=r["subject"],
                email_sent_date=r["email_sent_date"],
                clean_text=r["clean_text"],
                links=json.loads(r["links_json"]),
                content_hash=r["content_hash"] or "",
                topic_key=r["topic_key"] or "",
            )
            for r in rows
        ]

    def _row_to_item(
        self,
        row: sqlite3.Row,
        school_timezone: str,
        today_override: Optional[date] = None,
    ) -> SchoolItem:
        history_rows = self.conn.execute(
            """
            SELECT changed_at, note, previous_due_date, new_due_date, source_message_id, source_subject
            FROM item_history
            WHERE item_id = ? AND household_id = ?
            ORDER BY changed_at DESC
            """,
            (row["id"], row["household_id"]),
        ).fetchall()
        history = [
            ItemHistoryEntry(
                changed_at=h["changed_at"],
                note=h["note"],
                previous_due_date=h["previous_due_date"],
                new_due_date=h["new_due_date"],
                source_message_id=h["source_message_id"],
                source_subject=h["source_subject"],
            )
            for h in history_rows
        ]
        due_date = row["due_date"]
        return SchoolItem(
            id=row["id"],
            household_id=row["household_id"],
            title=row["title"],
            type=row["type"],
            due_date=due_date,
            due_time=row["due_time"],
            event_end_date=row["event_end_date"],
            grades=json.loads(row["grades_json"]),
            action_needed=row["action_needed"],
            link=row["link"],
            status=row["status"],
            needs_review=bool(row["needs_review"]),
            review_reason=row["review_reason"],
            source_message_id=row["source_message_id"],
            source_quote=row["source_quote"],
            email_sent_date=row["email_sent_date"],
            email_subject=row["email_subject"],
            sender=row["sender"],
            priority=calculate_priority(due_date, school_timezone, today_override),
            history=history,
        )

    def list_items(
        self,
        household_id: str,
        status: Optional[ItemStatus] = None,
        apply_grade_filter: bool = True,
        today_override: Optional[date] = None,
    ) -> list[SchoolItem]:
        settings = self.get_household_settings(household_id)
        query = "SELECT * FROM items WHERE household_id = ?"
        params: list[object] = [household_id]
        if status is not None:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY CASE WHEN due_date IS NULL THEN 1 ELSE 0 END, due_date ASC, title ASC"
        rows = self.conn.execute(query, params).fetchall()
        items = [
            self._row_to_item(r, settings.school_timezone, today_override) for r in rows
        ]
        if apply_grade_filter:
            items = [i for i in items if item_matches_grade(i, settings.child_grade)]
        return items

    def update_item(
        self,
        household_id: str,
        item_id: str,
        patch: ItemUpdateRequest,
        today_override: Optional[date] = None,
    ) -> SchoolItem:
        settings = self.get_household_settings(household_id)
        row = self.conn.execute(
            "SELECT * FROM items WHERE id = ? AND household_id = ?",
            (item_id, household_id),
        ).fetchone()
        if not row:
            raise KeyError(f"Item {item_id} not found for household {household_id}")

        fields: dict[str, object] = {}
        if patch.status is not None:
            fields["status"] = patch.status
        if patch.due_date is not None:
            fields["due_date"] = patch.due_date
        if patch.due_time is not None:
            fields["due_time"] = patch.due_time
        if patch.grades is not None:
            fields["grades_json"] = json.dumps(patch.grades)
        if patch.needs_review is not None:
            fields["needs_review"] = int(patch.needs_review)
            if patch.needs_review is False and patch.review_reason is None:
                fields["review_reason"] = None
        if patch.review_reason is not None:
            fields["review_reason"] = patch.review_reason

        if fields:
            fields["updated_at"] = datetime.now(timezone.utc).isoformat()
            assignments = ", ".join(f"{k} = ?" for k in fields)
            self.conn.execute(
                f"UPDATE items SET {assignments} WHERE id = ? AND household_id = ?",
                [*fields.values(), item_id, household_id],
            )
            self.conn.commit()

        updated = self.conn.execute(
            "SELECT * FROM items WHERE id = ? AND household_id = ?",
            (item_id, household_id),
        ).fetchone()
        return self._row_to_item(updated, settings.school_timezone, today_override)
