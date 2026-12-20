from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    db_path: str
    chroma_path: str
    default_timezone: str
    llm_provider: str
    gemini_api_key: str
    gemini_model: str
    gemini_embedding_model: str
    encryption_key: str
    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str
    frontend_url: str
    vapid_public_key: str
    vapid_private_key: str
    vapid_subject: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    smtp_from: str
    outbox_path: str
    public_demo_mode: bool = False
    chat_rate_limit_per_hour: int = 20
    trusted_proxy_hops: int = 2
    cors_origins: tuple[str, ...] = ()


def get_settings() -> Settings:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    configured_provider = os.getenv("SCHOOLPOST_LLM_PROVIDER", "").strip().lower()
    if configured_provider in ("gemini", "mock"):
        llm_provider = configured_provider
    else:
        llm_provider = "gemini" if gemini_key else "mock"

    public_demo_raw = os.getenv("SCHOOLPOST_PUBLIC_DEMO_MODE", "").strip().lower()
    public_demo_mode = public_demo_raw in ("1", "true", "yes", "on")
    rate_limit_raw = os.getenv("SCHOOLPOST_CHAT_RATE_LIMIT_PER_HOUR", "20").strip()
    try:
        chat_rate_limit_per_hour = max(1, int(rate_limit_raw or "20"))
    except ValueError:
        chat_rate_limit_per_hour = 20
    proxy_hops_raw = os.getenv("SCHOOLPOST_TRUSTED_PROXY_HOPS", "2").strip()
    try:
        trusted_proxy_hops = max(0, int(proxy_hops_raw if proxy_hops_raw != "" else "2"))
    except ValueError:
        trusted_proxy_hops = 2
    extra_cors = tuple(
        origin.strip().rstrip("/")
        for origin in os.getenv("CORS_ORIGINS", "").split(",")
        if origin.strip()
    )

    return Settings(
        db_path=os.getenv("SCHOOLPOST_DB_PATH", str(BASE_DIR / "data" / "schoolpost.db")),
        chroma_path=os.getenv("SCHOOLPOST_CHROMA_PATH", str(BASE_DIR / "data" / "chroma")),
        default_timezone=os.getenv("SCHOOLPOST_DEFAULT_TIMEZONE", "America/Chicago"),
        llm_provider=llm_provider,
        gemini_api_key=gemini_key,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        gemini_embedding_model=os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001"),
        encryption_key=os.getenv("SCHOOLPOST_ENCRYPTION_KEY", ""),
        google_client_id=os.getenv("GOOGLE_CLIENT_ID", ""),
        google_client_secret=os.getenv("GOOGLE_CLIENT_SECRET", ""),
        google_redirect_uri=os.getenv(
            "GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/google/callback"
        ),
        frontend_url=os.getenv("FRONTEND_URL", "http://localhost:3000"),
        vapid_public_key=os.getenv("VAPID_PUBLIC_KEY", "").strip(),
        vapid_private_key=os.getenv("VAPID_PRIVATE_KEY", "").strip(),
        vapid_subject=os.getenv("VAPID_SUBJECT", "mailto:reminders@example.com").strip(),
        smtp_host=os.getenv("SMTP_HOST", "").strip(),
        smtp_port=int(os.getenv("SMTP_PORT", "587") or "587"),
        smtp_user=os.getenv("SMTP_USER", "").strip(),
        smtp_password=os.getenv("SMTP_PASSWORD", "").strip(),
        smtp_from=os.getenv("SMTP_FROM", "").strip(),
        outbox_path=os.getenv(
            "SCHOOLPOST_OUTBOX_PATH", str(BASE_DIR / "data" / "reminder_outbox.jsonl")
        ),
        public_demo_mode=public_demo_mode,
        chat_rate_limit_per_hour=chat_rate_limit_per_hour,
        trusted_proxy_hops=trusted_proxy_hops,
        cors_origins=extra_cors,
    )
