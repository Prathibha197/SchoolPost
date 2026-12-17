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


def get_settings() -> Settings:
    return Settings(
        db_path=os.getenv("SCHOOLPOST_DB_PATH", str(BASE_DIR / "data" / "schoolpost.db")),
        chroma_path=os.getenv("SCHOOLPOST_CHROMA_PATH", str(BASE_DIR / "data" / "chroma")),
        default_timezone=os.getenv("SCHOOLPOST_DEFAULT_TIMEZONE", "America/Chicago"),
        llm_provider=os.getenv("SCHOOLPOST_LLM_PROVIDER", "mock"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        gemini_embedding_model=os.getenv("GEMINI_EMBEDDING_MODEL", "text-embedding-004"),
        encryption_key=os.getenv("SCHOOLPOST_ENCRYPTION_KEY", ""),
        google_client_id=os.getenv("GOOGLE_CLIENT_ID", ""),
        google_client_secret=os.getenv("GOOGLE_CLIENT_SECRET", ""),
        google_redirect_uri=os.getenv(
            "GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/google/callback"
        ),
        frontend_url=os.getenv("FRONTEND_URL", "http://localhost:3000"),
    )
