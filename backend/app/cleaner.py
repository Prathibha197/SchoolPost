from __future__ import annotations

import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .models import CleanedEmail, RawEmailInput

TRACKING_QUERY_PREFIXES = ("utm_", "mc_", "fbclid", "gclid", "yclid", "igshid", "trk")
TRACKING_HOST_SUBSTRINGS = (
    "list-manage.com/track",
    "sendgrid.net/wf/open",
    "mailchi.mp",
    "click.pstmrk.it",
    "mandrillapp.com/track",
)
FOOTER_PATTERNS = [
    r"(?im)^[-_]{2,}\s*$",
    r"(?im)^unsubscribe\b.*$",
    r"(?im)^manage (?:your )?(?:email )?preferences\b.*$",
    r"(?im)^you are receiving this (?:email|message) because\b.*$",
    r"(?im)^view this email in your browser\b.*$",
    r"(?im)^confidentiality notice:.*$",
    r"(?im)^sent from my (?:iphone|ipad|android).*$",
]

FORWARD_HEADER_RE = re.compile(
    r"(?im)(?:-{3,}\s*Forwarded message\s*-{3,}|Begin forwarded message:|Original Message)"
)
FORWARDED_DATE_RE = re.compile(
    r"(?im)^(?:Date|Sent)\s*:\s*(.+)$"
)
IMAGE_OR_LINK_HINT_RE = re.compile(
    r"(?i)\b(?:attached\s+(?:flyer|image|poster|pdf)|see\s+(?:the\s+)?(?:flyer|image|attached)|flyer\s+below|click\s+the\s+link\s+for\s+(?:all\s+)?details)\b"
)


def parse_email_datetime(raw: str, school_timezone: str) -> datetime:
    tz = ZoneInfo(school_timezone)
    cleaned = raw.strip()
    # Normalize "at" in Gmail-style forwarded dates e.g. "Mon, Oct 5, 2026 at 9:14 AM"
    cleaned = re.sub(r"\s+at\s+", " ", cleaned, flags=re.IGNORECASE)

    # Try ISO 8601 first
    try:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        return dt.astimezone(tz)
    except ValueError:
        pass

    # Try RFC 2822
    try:
        dt = parsedate_to_datetime(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        return dt.astimezone(tz)
    except (TypeError, ValueError):
        pass

    # Try common Gmail forwarded formats like "Mon, Oct 5, 2026 9:14 AM" or "October 5, 2026 9:14 AM"
    for fmt in (
        "%a, %b %d, %Y %I:%M %p",
        "%A, %B %d, %Y %I:%M %p",
        "%b %d, %Y %I:%M %p",
        "%B %d, %Y %I:%M %p",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(cleaned, fmt).replace(tzinfo=tz)
            return dt
        except ValueError:
            continue

    raise ValueError(f"Unparseable email date: {raw!r}")


def strip_tracking_url(url: str) -> str | None:
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    full_lower = url.lower()
    if any(tok in full_lower for tok in TRACKING_HOST_SUBSTRINGS):
        return None
    kept_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not any(k.lower().startswith(p) for p in TRACKING_QUERY_PREFIXES)
    ]
    return urlunparse(parsed._replace(query=urlencode(kept_query)))


def html_to_clean_text(html: str) -> tuple[str, list[str], bool]:
    soup = BeautifulSoup(html, "html.parser")
    has_non_tracking_image = False

    for tag in soup(["script", "style", "noscript", "head"]):
        tag.decompose()

    for img in soup.find_all("img"):
        src = (img.get("src") or "").lower()
        w = str(img.get("width") or "")
        h = str(img.get("height") or "")
        is_pixel = w in ("0", "1") or h in ("0", "1") or any(
            t in src for t in TRACKING_HOST_SUBSTRINGS
        )
        if not is_pixel:
            has_non_tracking_image = True
        alt = (img.get("alt") or "").strip()
        if alt and not is_pixel:
            img.replace_with(f" [Image: {alt}] ")
        else:
            img.decompose()

    links: list[str] = []
    for a in soup.find_all("a", href=True):
        clean_url = strip_tracking_url(str(a["href"]))
        label = a.get_text(" ", strip=True)
        if clean_url:
            if clean_url not in links:
                links.append(clean_url)
            if label and clean_url not in label:
                a.replace_with(f"{label} ({clean_url})")
            else:
                a.replace_with(clean_url)
        else:
            a.replace_with(label)

    text = soup.get_text("\n")
    return text, links, has_non_tracking_image


def strip_footers_and_normalize(text: str) -> tuple[str, list[str]]:
    links: list[str] = []
    # Strip tracking params from inline plain-text URLs
    def _replace_url(match: re.Match[str]) -> str:
        raw_url = match.group(0)
        cleaned = strip_tracking_url(raw_url)
        if cleaned:
            if cleaned not in links:
                links.append(cleaned)
            return cleaned
        return ""

    text = re.sub(r"https?://[^\s)>\]\"']+", _replace_url, text)

    lines = [line.rstrip() for line in text.splitlines()]
    kept_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if re.match(
            r"(?i)^(?:unsubscribe|manage (?:your )?(?:email )?preferences|you are receiving this (?:email|message) because|view this email in your browser)\b",
            stripped,
        ):
            # Stop at newsletter footer block
            break
        kept_lines.append(stripped)

    normalized = "\n".join(kept_lines)
    for pat in FOOTER_PATTERNS:
        normalized = re.sub(pat, "", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    return normalized, links


def clean_email(raw: RawEmailInput, school_timezone: str = "America/Chicago") -> CleanedEmail:
    links: list[str] = []
    has_image = raw.has_image_attachments

    if raw.html_body:
        text, html_links, html_has_img = html_to_clean_text(raw.html_body)
        links.extend(html_links)
        has_image = has_image or html_has_img
    else:
        text = raw.text_body or ""

    clean_text, text_links = strip_footers_and_normalize(text)
    for u in text_links:
        if u not in links:
            links.append(u)

    header_dt = parse_email_datetime(raw.sent_at, school_timezone)
    effective_dt = header_dt
    is_forwarded = False

    fwd_match = FORWARD_HEADER_RE.search(clean_text)
    if fwd_match:
        is_forwarded = True
        after_marker = clean_text[fwd_match.end() : fwd_match.end() + 500]
        date_match = FORWARDED_DATE_RE.search(after_marker)
        if date_match:
            try:
                effective_dt = parse_email_datetime(date_match.group(1), school_timezone)
            except ValueError:
                pass

    has_flyer_hint = bool(IMAGE_OR_LINK_HINT_RE.search(clean_text))

    return CleanedEmail(
        message_id=raw.message_id,
        sender=raw.sender.strip().lower(),
        subject=raw.subject.strip(),
        header_sent_at=header_dt.isoformat(),
        effective_sent_at=effective_dt.isoformat(),
        effective_sent_date=effective_dt.date().isoformat(),
        is_forwarded=is_forwarded,
        clean_text=clean_text,
        links=links,
        has_image_or_flyer_reference=has_image or has_flyer_hint,
    )
