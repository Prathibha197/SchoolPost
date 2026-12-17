from __future__ import annotations

from datetime import date
from typing import Optional

from .db import Database
from .models import ReminderDigest


def build_daily_reminder(
    db: Database,
    household_id: str,
    today_override: Optional[date] = None,
) -> ReminderDigest:
    settings = db.get_household_settings(household_id)
    open_items = db.list_items(
        household_id,
        status="open",
        apply_grade_filter=True,
        today_override=today_override,
    )

    overdue = [i for i in open_items if i.priority == "Overdue"]
    due_soon = [i for i in open_items if i.priority == "Due soon"]
    needs_review = [i for i in open_items if i.needs_review]

    lines: list[str] = [
        f"SchoolPost Daily Reminder ({settings.school_name} · Grade {settings.child_grade} · {settings.school_timezone})"
    ]
    if not overdue and not due_soon and not needs_review:
        lines.append("All caught up! No overdue, due-soon, or review items right now.")
    else:
        if overdue:
            lines.append(f"\nOverdue ({len(overdue)}):")
            for item in overdue:
                lines.append(
                    f"- {item.title} (due {item.due_date}; from '{item.email_subject}', {item.email_sent_date})"
                )
        if due_soon:
            lines.append(f"\nDue soon ({len(due_soon)}):")
            for item in due_soon:
                time_part = f" at {item.due_time}" if item.due_time else ""
                lines.append(
                    f"- {item.title} (due {item.due_date}{time_part}; from '{item.email_subject}', {item.email_sent_date})"
                )
        if needs_review:
            lines.append(f"\nNeeds review ({len(needs_review)}):")
            for item in needs_review:
                lines.append(
                    f"- {item.title} ({item.review_reason or 'needs_review'}; from '{item.email_subject}', {item.email_sent_date})"
                )

    return ReminderDigest(
        household_id=household_id,
        enabled=settings.reminder_enabled,
        scheduled_time=settings.reminder_time,
        timezone=settings.school_timezone,
        overdue_count=len(overdue),
        due_soon_count=len(due_soon),
        needs_review_count=len(needs_review),
        overdue=overdue,
        due_soon=due_soon,
        needs_review=needs_review,
        summary_text="\n".join(lines),
    )
