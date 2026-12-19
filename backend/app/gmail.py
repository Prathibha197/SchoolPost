from __future__ import annotations

import base64
import json
import re
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from email.utils import parseaddr
from typing import TYPE_CHECKING, Any, Optional
from urllib.parse import urlencode

import httpx

from .crypto import TokenCipher
from .db import Database
from .extractor import ingest_email
from .llm import LLMProvider
from .models import RawEmailInput, SyncResult

if TYPE_CHECKING:
    from .vectorstore import VectorStore

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GMAIL_MESSAGES_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"


class AuthExpiredError(Exception):
    """Raised when Google access and refresh tokens are expired or revoked."""


class ScopeViolationError(Exception):
    """Raised if OAuth grant includes anything other than gmail.readonly."""


def extract_email_address(raw_sender: str) -> str:
    _, addr = parseaddr(raw_sender or "")
    return (addr or raw_sender).strip().lower()


def sender_matches_allowlist(raw_sender: str, allowlist: list[str]) -> bool:
    if not allowlist:
        return False
    addr = extract_email_address(raw_sender)
    if "@" not in addr:
        return False
    for entry in allowlist:
        clean = entry.strip().lower()
        if not clean:
            continue
        if "@" in clean:
            if addr == clean:
                return True
        elif addr.endswith(f"@{clean}"):
            return True
    return False


def build_gmail_search_query(allowlist: list[str]) -> str:
    terms = [f"from:{s.strip().lower()}" for s in allowlist if s.strip()]
    if not terms:
        return ""
    if len(terms) == 1:
        return terms[0]
    return "(" + " OR ".join(terms) + ")"


def _decode_b64url(data: str) -> str:
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")


def parse_gmail_message_payload(payload: dict[str, Any]) -> tuple[Optional[str], Optional[str], bool]:
    """Recursively extract HTML, plain text, and image attachment flag from Gmail MIME payload."""
    html_parts: list[str] = []
    text_parts: list[str] = []
    has_image = False

    def walk(part: dict[str, Any]) -> None:
        nonlocal has_image
        mime = (part.get("mimeType") or "").lower()
        body = part.get("body") or {}
        data = body.get("data")
        filename = (part.get("filename") or "").lower()

        if mime.startswith("image/") or filename.endswith((".png", ".jpg", ".jpeg", ".gif", ".pdf")):
            has_image = True

        if data and mime == "text/html":
            html_parts.append(_decode_b64url(data))
        elif data and mime == "text/plain":
            text_parts.append(_decode_b64url(data))

        for sub in part.get("parts") or []:
            walk(sub)

    walk(payload)
    html_body = "\n".join(html_parts) if html_parts else None
    text_body = "\n".join(text_parts) if text_parts else None
    return html_body, text_body, has_image


class GmailProvider(ABC):
    @abstractmethod
    def build_auth_url(self, state: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def exchange_code(self, code: str) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def refresh_access_token(self, refresh_token: str) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def fetch_messages(self, access_token: str, senders: list[str]) -> list[RawEmailInput]:
        raise NotImplementedError

    @abstractmethod
    def revoke_token(self, token: str) -> None:
        raise NotImplementedError


class LiveGmailProvider(GmailProvider):
    def __init__(self, client_id: str, client_secret: str, redirect_uri: str) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri

    def build_auth_url(self, state: str) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": f"{GMAIL_READONLY_SCOPE} email profile",
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"

    def exchange_code(self, code: str) -> dict[str, Any]:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": self.redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            if resp.status_code != 200:
                raise AuthExpiredError("Failed to exchange Google OAuth code")
            token_data = resp.json()
            granted_scopes = set((token_data.get("scope") or "").split())
            if GMAIL_READONLY_SCOPE not in granted_scopes or any(
                "gmail." in s and s != GMAIL_READONLY_SCOPE for s in granted_scopes
            ):
                raise ScopeViolationError("Only gmail.readonly Gmail scope is permitted")

            info = client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {token_data['access_token']}"},
            )
            profile = info.json() if info.status_code == 200 else {}
            return {
                "access_token": token_data["access_token"],
                "refresh_token": token_data.get("refresh_token"),
                "expires_in": token_data.get("expires_in", 3600),
                "scope": GMAIL_READONLY_SCOPE,
                "email": profile.get("email", "parent@example.com"),
                "name": profile.get("name", "Parent"),
            }

    def refresh_access_token(self, refresh_token: str) -> dict[str, Any]:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            if resp.status_code != 200:
                raise AuthExpiredError("Google sign-in has expired. Please reconnect Gmail.")
            return resp.json()

    def fetch_messages(self, access_token: str, senders: list[str]) -> list[RawEmailInput]:
        query = build_gmail_search_query(senders)
        if not query:
            return []

        headers = {"Authorization": f"Bearer {access_token}"}
        messages: list[RawEmailInput] = []
        with httpx.Client(timeout=20.0) as client:
            list_resp = client.get(
                GMAIL_MESSAGES_URL,
                headers=headers,
                params={"q": query, "maxResults": 50},
            )
            if list_resp.status_code == 401:
                raise AuthExpiredError("Gmail access token expired")
            list_resp.raise_for_status()

            for item in list_resp.json().get("messages") or []:
                msg_id = item["id"]
                msg_resp = client.get(
                    f"{GMAIL_MESSAGES_URL}/{msg_id}",
                    headers=headers,
                    params={"format": "full"},
                )
                if msg_resp.status_code == 401:
                    raise AuthExpiredError("Gmail access token expired")
                msg_resp.raise_for_status()
                data = msg_resp.json()
                payload = data.get("payload") or {}
                hdrs = {
                    (h.get("name") or "").lower(): h.get("value") or ""
                    for h in (payload.get("headers") or [])
                }
                sender = extract_email_address(hdrs.get("from", ""))
                if not sender_matches_allowlist(sender, senders):
                    continue
                html_body, text_body, has_img = parse_gmail_message_payload(payload)
                messages.append(
                    RawEmailInput(
                        message_id=msg_id,
                        sender=sender,
                        subject=hdrs.get("subject", "(No subject)"),
                        sent_at=hdrs.get("date", datetime.now(timezone.utc).isoformat()),
                        html_body=html_body,
                        text_body=text_body,
                        has_image_attachments=has_img,
                    )
                )
        return messages

    def revoke_token(self, token: str) -> None:
        if not token:
            return
        with httpx.Client(timeout=10.0) as client:
            client.post(GOOGLE_REVOKE_URL, params={"token": token})


class MockGmailProvider(GmailProvider):
    """In-memory Gmail provider for tests and offline verification."""

    def __init__(self, messages: Optional[list[RawEmailInput]] = None) -> None:
        self.messages = messages or []
        self.revoked_tokens: list[str] = []
        self.expired_tokens: set[str] = set()
        self.fail_refresh: bool = False

    def build_auth_url(self, state: str) -> str:
        return f"https://accounts.google.com/o/oauth2/v2/auth?scope={GMAIL_READONLY_SCOPE}&state={state}"

    def exchange_code(self, code: str) -> dict[str, Any]:
        if code == "bad_scope":
            raise ScopeViolationError("Only gmail.readonly Gmail scope is permitted")
        return {
            "access_token": f"mock-access-{code}",
            "refresh_token": f"mock-refresh-{code}",
            "expires_in": 3600,
            "scope": GMAIL_READONLY_SCOPE,
            "email": "maya.patel@example.com",
            "name": "Maya Patel",
        }

    def refresh_access_token(self, refresh_token: str) -> dict[str, Any]:
        if self.fail_refresh or not refresh_token:
            raise AuthExpiredError("Google sign-in has expired. Please reconnect Gmail.")
        return {"access_token": "mock-refreshed-access", "expires_in": 3600}

    def fetch_messages(self, access_token: str, senders: list[str]) -> list[RawEmailInput]:
        if access_token in self.expired_tokens:
            raise AuthExpiredError("Gmail access token expired")
        return [
            m for m in self.messages if sender_matches_allowlist(m.sender, senders)
        ]

    def revoke_token(self, token: str) -> None:
        if token:
            self.revoked_tokens.append(token)


def sync_parent_gmail(
    db: Database,
    llm: LLMProvider,
    gmail: GmailProvider,
    cipher: TokenCipher,
    household_id: str,
    parent_id: str,
    vector_store: Optional["VectorStore"] = None,
) -> SyncResult:
    parent = db.get_parent_row(household_id, parent_id)
    enc = parent["encrypted_token"]
    if not enc:
        raise AuthExpiredError("No Gmail token connected for this parent")

    try:
        token_bundle = json.loads(cipher.decrypt(enc))
    except (ValueError, json.JSONDecodeError) as exc:
        db.set_parent_auth_expired(household_id, parent_id, True)
        raise AuthExpiredError(
            "Stored Gmail credentials could not be decrypted. Please reconnect Gmail."
        ) from exc
    access_token = token_bundle.get("access_token", "")
    refresh_token = token_bundle.get("refresh_token")

    settings = db.get_household_settings(household_id)
    now_iso = datetime.now(timezone.utc).isoformat()

    if not settings.senders:
        db.set_parent_auth_expired(household_id, parent_id, False)
        db.mark_parent_synced(household_id, parent_id, now_iso)
        return SyncResult(
            synced_emails=0,
            skipped_duplicates=0,
            items_affected=0,
            last_synced_at=now_iso,
        )

    try:
        fetched = gmail.fetch_messages(access_token, settings.senders)
    except AuthExpiredError:
        if not refresh_token:
            db.set_parent_auth_expired(household_id, parent_id, True)
            raise
        try:
            refreshed = gmail.refresh_access_token(refresh_token)
        except AuthExpiredError:
            db.set_parent_auth_expired(household_id, parent_id, True)
            raise
        token_bundle["access_token"] = refreshed["access_token"]
        db.update_parent_tokens(
            household_id,
            parent_id,
            cipher.encrypt(json.dumps(token_bundle)),
        )
        try:
            fetched = gmail.fetch_messages(token_bundle["access_token"], settings.senders)
        except AuthExpiredError:
            db.set_parent_auth_expired(household_id, parent_id, True)
            raise

    synced_emails = 0
    skipped_duplicates = 0
    items_affected = 0

    for raw in fetched:
        if not sender_matches_allowlist(raw.sender, settings.senders):
            continue
        if db.email_exists(household_id, raw.message_id):
            skipped_duplicates += 1
            continue
        affected = ingest_email(
            db=db,
            llm=llm,
            household_id=household_id,
            raw_email=raw,
            owner_parent_id=parent_id,
            vector_store=vector_store,
        )
        synced_emails += 1
        items_affected += len(affected)

    db.set_parent_auth_expired(household_id, parent_id, False)
    db.mark_parent_synced(household_id, parent_id, now_iso)
    return SyncResult(
        synced_emails=synced_emails,
        skipped_duplicates=skipped_duplicates,
        items_affected=items_affected,
        last_synced_at=now_iso,
    )


def disconnect_parent_gmail(
    db: Database,
    gmail: GmailProvider,
    cipher: TokenCipher,
    household_id: str,
    parent_id: str,
    vector_store: Optional["VectorStore"] = None,
) -> None:
    parent = db.get_parent_row(household_id, parent_id)
    enc = parent["encrypted_token"]
    if enc:
        try:
            bundle = json.loads(cipher.decrypt(enc))
            token_to_revoke = bundle.get("refresh_token") or bundle.get("access_token") or ""
            gmail.revoke_token(token_to_revoke)
        except ValueError:
            pass
    if vector_store is not None:
        vector_store.delete_by_parent(household_id, parent_id)
    db.delete_parent_data(household_id, parent_id)
