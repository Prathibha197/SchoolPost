from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

ItemType = Literal["homework", "test", "project", "event", "parent_action"]
ItemStatus = Literal["open", "done"]
PriorityGroup = Literal["Overdue", "Due soon", "Upcoming"]
ReviewReason = Literal["missing_date", "unclear_grade", "image_or_link_only"]


class RawEmailInput(BaseModel):
    message_id: str
    sender: str
    subject: str
    sent_at: str  # ISO 8601 datetime or RFC 2822 string
    html_body: Optional[str] = None
    text_body: Optional[str] = None
    has_image_attachments: bool = False


class CleanedEmail(BaseModel):
    message_id: str
    sender: str
    subject: str
    header_sent_at: str
    effective_sent_at: str  # ISO 8601 in school timezone (forwarded date if forwarded)
    effective_sent_date: str  # YYYY-MM-DD in school timezone
    is_forwarded: bool = False
    clean_text: str
    links: list[str] = Field(default_factory=list)
    has_image_or_flyer_reference: bool = False


class ExtractedItemCandidate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    type: ItemType
    # Either an explicit YYYY-MM-DD date or a relative phrase like "Thursday night"
    date_expression: Optional[str] = None
    due_date: Optional[str] = None
    due_time: Optional[str] = None  # HH:MM (24h)
    event_end_date: Optional[str] = None
    grades: list[str] = Field(default_factory=list)  # e.g. ["2"], ["All"], ["K"], or []
    action_needed: str = Field(min_length=1)
    link: Optional[str] = None
    needs_review: bool = False
    review_reason: Optional[ReviewReason] = None
    source_quote: str = Field(min_length=1)


class ExtractionBatch(BaseModel):
    items: list[ExtractedItemCandidate] = Field(default_factory=list)


class ItemHistoryEntry(BaseModel):
    changed_at: str
    note: str
    previous_due_date: Optional[str] = None
    new_due_date: Optional[str] = None
    source_message_id: str
    source_subject: str


class SchoolItem(BaseModel):
    id: str
    household_id: str
    title: str
    type: ItemType
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    event_end_date: Optional[str] = None
    grades: list[str] = Field(default_factory=list)
    action_needed: str
    link: Optional[str] = None
    status: ItemStatus = "open"
    needs_review: bool = False
    review_reason: Optional[ReviewReason] = None
    source_message_id: str
    source_quote: str
    email_sent_date: str
    email_subject: str
    sender: str
    priority: Optional[PriorityGroup] = None
    history: list[ItemHistoryEntry] = Field(default_factory=list)


class HouseholdSettingsModel(BaseModel):
    household_id: str
    school_name: str = "Maple Grove Elementary"
    child_grade: str = "2"
    school_timezone: str = "America/Chicago"
    parent_timezone: str = "America/Chicago"
    reminder_enabled: bool = True
    reminder_time: str = "18:00"
    senders: list[str] = Field(default_factory=list)


class ItemUpdateRequest(BaseModel):
    status: Optional[ItemStatus] = None
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    grades: Optional[list[str]] = None
    needs_review: Optional[bool] = None
    review_reason: Optional[ReviewReason] = None


class ParentPublic(BaseModel):
    id: str
    household_id: str
    name: str
    email: str
    connected: bool
    auth_expired: bool = False
    last_synced_at: Optional[str] = None


class SyncResult(BaseModel):
    synced_emails: int
    skipped_duplicates: int
    items_affected: int
    last_synced_at: str


class OAuthStartResponse(BaseModel):
    auth_url: str
    state: str
    scope: str


class EmailSummary(BaseModel):
    id: str
    source_message_id: str
    sender: str
    subject: str
    email_sent_date: str
    clean_text: str
    links: list[str] = Field(default_factory=list)
    content_hash: str = ""
    topic_key: str = ""


class ReminderDigest(BaseModel):
    household_id: str
    enabled: bool
    scheduled_time: str
    timezone: str
    overdue_count: int
    due_soon_count: int
    needs_review_count: int
    overdue: list[SchoolItem] = Field(default_factory=list)
    due_soon: list[SchoolItem] = Field(default_factory=list)
    needs_review: list[SchoolItem] = Field(default_factory=list)
    summary_text: str


class ChatSource(BaseModel):
    source_message_id: str
    subject: str
    sender: str
    email_sent_date: str
    source_quote: str
    chunk_index: Optional[int] = None
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    link: Optional[str] = None


class ChatHistoryNote(BaseModel):
    source_message_id: str
    subject: str
    email_sent_date: str
    note: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class ChatResponse(BaseModel):
    answer: str
    refused: bool
    route: Literal["database", "retrieval", "both"]
    tools_used: list[str] = Field(default_factory=list)
    routing_mode: str = "Rule-based routing (Mock AI)"
    embedding_warning: Optional[str] = None
    sources: list[ChatSource] = Field(default_factory=list)
    history: list[ChatHistoryNote] = Field(default_factory=list)


class PushSubscriptionRequest(BaseModel):
    endpoint: str
    p256dh: str
    auth: str


class ReminderDeliveryRecord(BaseModel):
    id: str
    household_id: str
    local_date: str
    channel: Literal["web_push", "email_smtp", "email_outbox_local"]
    status: str
    push_title: Optional[str] = None
    push_body: Optional[str] = None
    summary_text: str
    created_at: str


class ReminderSendResult(BaseModel):
    sent: bool
    skipped_reason: Optional[str] = None
    local_date: str
    deliveries: list[ReminderDeliveryRecord] = Field(default_factory=list)



