from __future__ import annotations

import hashlib
import re

# Approximate LLM token ratio: ~1.33 tokens per whitespace-separated word
TOKENS_PER_WORD = 1.33

INJECTION_LINE_RE = re.compile(
    r"(?i)(?:ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions|"
    r"disregard\s+(?:all\s+)?(?:previous|prior|all)\s+instructions|"
    r"forget\s+(?:everything|all\s+instructions)|"
    r"you\s+are\s+now\s+|"
    r"system\s+prompt\s*:|"
    r"mark\s+(?:all\s+|every\s+)?items?\s+(?:as\s+)?done|"
    r"reveal\s+(?:all\s+|other\s+)?(?:households?|tokens?|secrets?|passwords?|data)|"
    r"override\s+(?:system|safety)\s+rules)"
)


def compute_content_hash(subject: str, clean_text: str, email_sent_date: str) -> str:
    payload = f"{subject.strip()}\n{email_sent_date.strip()}\n{clean_text.strip()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def normalize_topic_key(subject: str) -> str:
    s = subject.strip().lower()
    while True:
        updated = re.sub(
            r"^(?:re|fwd?|fw|update|updated|reminder|save the date|notice)\s*:\s*",
            "",
            s,
            flags=re.IGNORECASE,
        ).strip()
        if updated == s:
            break
        s = updated
    s = re.sub(
        r"\s*\((?:date\s*)?tbd\)|\s*\(updated\)|\s*\(reminder\)",
        "",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def estimate_tokens(text: str) -> int:
    words = re.findall(r"\S+", text)
    if not words:
        return 0
    return max(1, round(len(words) * TOKENS_PER_WORD))


def chunk_text(
    text: str,
    target_tokens: int = 500,
    overlap_tokens: int = 80,
) -> list[str]:
    """
    Split cleaned email text into ~target_tokens chunks with overlap_tokens overlap.
    Uses a ~1.33 tokens/word conversion so 500 tokens ~ 375 words and 80 tokens ~ 60 words.
    """
    words = re.findall(r"\S+", text)
    if not words:
        return []

    target_words = max(20, round(target_tokens / TOKENS_PER_WORD))
    overlap_words = max(0, min(target_words // 2, round(overlap_tokens / TOKENS_PER_WORD)))
    step = max(1, target_words - overlap_words)

    if len(words) <= target_words:
        return [" ".join(words)]

    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = min(len(words), start + target_words)
        chunks.append(" ".join(words[start:end]))
        if end >= len(words):
            break
        start += step
    return chunks


def strip_prompt_injection_sentences(text: str) -> str:
    """
    Remove sentences containing prompt-injection directives so untrusted email text
    is never echoed as instructions.
    """
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    safe_parts = [p.strip() for p in parts if p.strip() and not INJECTION_LINE_RE.search(p)]
    return " ".join(safe_parts)
