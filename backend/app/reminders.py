from __future__ import annotations

import json
import logging
import smtplib
from datetime import date, datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Callable, Optional
from zoneinfo import ZoneInfo

from .config import Settings
from .db import Database
from .models import ReminderDeliveryRecord, ReminderDigest, ReminderSendResult

logger = logging.getLogger(__name__)

PushSender = Callable[[dict[str, str], str, Settings], None]
SmtpSender = Callable[[str, str, list[str], Settings], None]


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


def build_short_push_payload(digest: ReminderDigest) -> tuple[str, str]:
    """
    Privacy-preserving push text: contains ONLY counts and the first item title;
    the full list opens inside the app.
    """
    ordered = digest.overdue + digest.due_soon + digest.needs_review
    total = len(ordered)
    if total == 0:
        return "School Post", "All caught up for today."

    first_title = ordered[0].title[:60]
    counts: list[str] = []
    if digest.overdue_count:
        counts.append(f"{digest.overdue_count} overdue")
    if digest.due_soon_count:
        counts.append(f"{digest.due_soon_count} due soon")
    if digest.needs_review_count:
        counts.append(f"{digest.needs_review_count} review")
    count_summary = ", ".join(counts)
    title = f"School Post: {total} item{'s' if total != 1 else ''} need attention"
    body = f"{count_summary} · Next: {first_title}"
    return title, body


def _default_push_sender(sub: dict[str, str], payload_json: str, cfg: Settings) -> None:
    from pywebpush import webpush

    webpush(
        subscription_info={
            "endpoint": sub["endpoint"],
            "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]},
        },
        data=payload_json,
        vapid_private_key=cfg.vapid_private_key,
        vapid_claims={"sub": cfg.vapid_subject},
    )


def _default_smtp_sender(
    subject: str, body: str, recipients: list[str], cfg: Settings
) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.smtp_from or cfg.smtp_user
    msg["To"] = ", ".join(recipients)
    msg.set_content(body)
    with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15) as server:
        server.starttls()
        if cfg.smtp_user and cfg.smtp_password:
            server.login(cfg.smtp_user, cfg.smtp_password)
        server.send_message(msg)


def send_household_reminder(
    db: Database,
    cfg: Settings,
    household_id: str,
    today_override: Optional[date] = None,
    is_scheduled: bool = False,
    push_sender: Optional[PushSender] = None,
    smtp_sender: Optional[SmtpSender] = None,
) -> ReminderSendResult:
    settings = db.get_household_settings(household_id)
    local_today = today_override or datetime.now(ZoneInfo(settings.school_timezone)).date()
    local_date_str = local_today.isoformat()

    digest = build_daily_reminder(db, household_id, today_override=local_today)
    total_attention = (
        digest.overdue_count + digest.due_soon_count + digest.needs_review_count
    )
    if total_attention == 0:
        return ReminderSendResult(
            sent=False,
            skipped_reason="nothing_due",
            local_date=local_date_str,
            deliveries=[],
        )

    if is_scheduled and not db.claim_daily_reminder_slot(household_id, local_date_str):
        return ReminderSendResult(
            sent=False,
            skipped_reason="already_sent_today",
            local_date=local_date_str,
            deliveries=[],
        )

    push_title, push_body = build_short_push_payload(digest)
    deliveries: list[ReminderDeliveryRecord] = []
    push_succeeded = False

    subs = db.list_push_subscriptions(household_id)
    if subs and cfg.vapid_private_key and cfg.vapid_public_key:
        sender_fn = push_sender or _default_push_sender
        payload_json = json.dumps(
            {"title": push_title, "body": push_body, "url": "/"}
        )
        for sub in subs:
            try:
                sender_fn(sub, payload_json, cfg)
                push_succeeded = True
                deliveries.append(
                    db.save_reminder_delivery(
                        household_id=household_id,
                        local_date=local_date_str,
                        channel="web_push",
                        status="sent",
                        summary_text=digest.summary_text,
                        push_title=push_title,
                        push_body=push_body,
                    )
                )
            except Exception as exc:
                logger.warning("Web Push delivery failed: %s", exc)
                deliveries.append(
                    db.save_reminder_delivery(
                        household_id=household_id,
                        local_date=local_date_str,
                        channel="web_push",
                        status=f"failed: {exc}",
                        summary_text=digest.summary_text,
                        push_title=push_title,
                        push_body=push_body,
                    )
                )

    # Email fallback (or when no push succeeded)
    if not push_succeeded:
        parents = db.list_parents(household_id)
        recipients = [p.email for p in parents if p.email]
        if cfg.smtp_host and recipients:
            email_fn = smtp_sender or _default_smtp_sender
            email_fn(push_title, digest.summary_text, recipients, cfg)
            deliveries.append(
                db.save_reminder_delivery(
                    household_id=household_id,
                    local_date=local_date_str,
                    channel="email_smtp",
                    status="sent_via_smtp",
                    summary_text=digest.summary_text,
                    push_title=push_title,
                    push_body=push_body,
                )
            )
        else:
            outbox_file = Path(cfg.outbox_path)
            outbox_file.parent.mkdir(parents=True, exist_ok=True)
            entry = {
                "household_id": household_id,
                "local_date": local_date_str,
                "status": "saved locally, not sent",
                "title": push_title,
                "body": digest.summary_text,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            with outbox_file.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")
            logger.info(
                "[Reminder Outbox] household=%s date=%s status=saved locally, not sent",
                household_id,
                local_date_str,
            )
            deliveries.append(
                db.save_reminder_delivery(
                    household_id=household_id,
                    local_date=local_date_str,
                    channel="email_outbox_local",
                    status="saved locally, not sent",
                    summary_text=digest.summary_text,
                    push_title=push_title,
                    push_body=push_body,
                )
            )

    return ReminderSendResult(
        sent=True,
        skipped_reason=None,
        local_date=local_date_str,
        deliveries=deliveries,
    )


def run_scheduled_reminders_tick(
    db: Database,
    cfg: Settings,
    now_utc: Optional[datetime] = None,
    push_sender: Optional[PushSender] = None,
    smtp_sender: Optional[SmtpSender] = None,
) -> list[ReminderSendResult]:
    """
    Evaluate every household's configured reminder_time in its school_timezone.
    Guaranteed to send at most once per household per local calendar date, even across restarts.
    """
    utc_now = now_utc or datetime.now(timezone.utc)
    if utc_now.tzinfo is None:
        utc_now = utc_now.replace(tzinfo=timezone.utc)

    results: list[ReminderSendResult] = []
    for hh_id in db.list_household_ids():
        hh_settings = db.get_household_settings(hh_id)
        if not hh_settings.reminder_enabled:
            continue
        local_now = utc_now.astimezone(ZoneInfo(hh_settings.school_timezone))
        if local_now.strftime("%H:%M") < hh_settings.reminder_time:
            continue
        results.append(
            send_household_reminder(
                db=db,
                cfg=cfg,
                household_id=hh_id,
                today_override=local_now.date(),
                is_scheduled=True,
                push_sender=push_sender,
                smtp_sender=smtp_sender,
            )
        )
    return results
