from __future__ import annotations

import json
import math
import secrets
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from .config import get_settings
from .crypto import TokenCipher
from .db import Database
from .demo_seed import ensure_demo_seeded_and_indexed, seed_demo_household
from .extractor import ingest_email
from .gmail import (
    GMAIL_READONLY_SCOPE,
    AuthExpiredError,
    GmailProvider,
    LiveGmailProvider,
    MockGmailProvider,
    ScopeViolationError,
    disconnect_parent_gmail,
    sync_parent_gmail,
)
from .llm import GeminiLLMProvider, LLMProvider, MockLLMProvider
from .mcp_agent import run_mcp_chat
from .mcp_client import MCPClientManager, MCPUnavailableError
from .models import (
    ChatRequest,
    ChatResponse,
    EmailSummary,
    HouseholdSettingsModel,
    ItemStatus,
    ItemUpdateRequest,
    OAuthStartResponse,
    ParentPublic,
    PushSubscriptionRequest,
    RawEmailInput,
    ReminderDeliveryRecord,
    ReminderDigest,
    ReminderSendResult,
    SchoolItem,
    SyncResult,
)
from .reminders import (
    build_daily_reminder,
    run_scheduled_reminders_tick,
    send_household_reminder,
)
from .vectorstore import VectorStore


def create_llm_provider() -> LLMProvider:
    settings = get_settings()
    if settings.llm_provider == "gemini" and settings.gemini_api_key:
        return GeminiLLMProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            embedding_model=settings.gemini_embedding_model,
        )
    return MockLLMProvider()


def create_gmail_provider() -> GmailProvider:
    settings = get_settings()
    if settings.public_demo_mode:
        return MockGmailProvider()
    if settings.google_client_id and settings.google_client_secret:
        return LiveGmailProvider(
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            redirect_uri=settings.google_redirect_uri,
        )
    return MockGmailProvider()


class SlidingWindowRateLimiter:
    """In-memory per-IP sliding window rate limiter for public /chat protection."""

    def __init__(self, max_requests: int, window_seconds: int = 3600) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, client_key: str, now: float | None = None) -> tuple[bool, int]:
        ts = time.monotonic() if now is None else now
        cutoff = ts - self.window_seconds
        with self._lock:
            bucket = self._hits[client_key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, math.ceil(bucket[0] + self.window_seconds - ts))
                return False, retry_after
            bucket.append(ts)
            return True, 0


def _client_ip(request: Request, trusted_proxy_hops: int = 2) -> str:
    """
    Resolve client IP from X-Forwarded-For trusting only the expected proxy hops.
    With Vercel -> Render (2 trusted hops), Render sees `<optional-spoof>, <client-ip>, <vercel-hop>`,
    so counting `trusted_proxy_hops` from the right ignores client-spoofed prefixes.
    """
    if trusted_proxy_hops > 0:
        forwarded = request.headers.get("x-forwarded-for", "").strip()
        if forwarded:
            hops = [part.strip() for part in forwarded.split(",") if part.strip()]
            if hops:
                if len(hops) >= trusted_proxy_hops:
                    return hops[-trusted_proxy_hops]
                return hops[0]
    return request.client.host if request.client else "unknown"


def create_app(
    db: Database | None = None,
    llm: LLMProvider | None = None,
    gmail: GmailProvider | None = None,
    cipher: TokenCipher | None = None,
    vector_store: VectorStore | None = None,
    mcp_manager: MCPClientManager | None = None,
    auto_seed_demo: bool | None = None,
    public_demo_mode: bool | None = None,
    chat_rate_limit_per_hour: int | None = None,
    trusted_proxy_hops: int | None = None,
) -> FastAPI:
    cfg = get_settings()
    is_public_demo = cfg.public_demo_mode if public_demo_mode is None else public_demo_mode
    rate_limit = (
        cfg.chat_rate_limit_per_hour
        if chat_rate_limit_per_hour is None
        else max(1, chat_rate_limit_per_hour)
    )
    proxy_hops = (
        cfg.trusted_proxy_hops
        if trusted_proxy_hops is None
        else max(0, trusted_proxy_hops)
    )
    should_auto_seed = (db is None) if auto_seed_demo is None else auto_seed_demo

    database = db or Database(cfg.db_path)
    database.ensure_household("household-demo")
    provider = llm or create_llm_provider()
    gmail_provider = gmail or create_gmail_provider()
    token_cipher = cipher or TokenCipher(cfg.encryption_key or None)
    vstore = vector_store or VectorStore(
        ":memory:" if cfg.db_path == ":memory:" else cfg.chroma_path
    )
    owns_mcp = mcp_manager is None
    mcp_mgr = mcp_manager or MCPClientManager(
        db_path=database.db_path,
        chroma_path=":memory:" if database.db_path == ":memory:" else cfg.chroma_path,
    )
    chat_limiter = SlidingWindowRateLimiter(max_requests=rate_limit, window_seconds=3600)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        from apscheduler.schedulers.background import BackgroundScheduler

        started_at = time.perf_counter()
        if should_auto_seed:
            seed_result = ensure_demo_seeded_and_indexed(
                database, provider, vstore, "household-demo"
            )
            _app.state.demo_seed_info = seed_result
        _app.state.startup_ms = round((time.perf_counter() - started_at) * 1000, 1)

        scheduler = BackgroundScheduler(timezone="UTC")
        scheduler.add_job(
            lambda: run_scheduled_reminders_tick(database, cfg),
            trigger="interval",
            minutes=1,
            id="schoolpost_daily_reminders",
            replace_existing=True,
        )
        scheduler.start()
        try:
            yield
        finally:
            scheduler.shutdown(wait=False)
            if owns_mcp:
                mcp_mgr.close_all()

    app = FastAPI(title="School Post API", version="0.7.0", lifespan=lifespan)
    cors_origins = list(
        dict.fromkeys([cfg.frontend_url, "http://localhost:3000", *cfg.cors_origins])
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.db = database
    app.state.llm = provider
    app.state.gmail = gmail_provider
    app.state.cipher = token_cipher
    app.state.vector_store = vstore
    app.state.mcp_manager = mcp_mgr
    app.state.startup_ms = 0.0
    app.state.demo_seed_info = {"ingested_emails": 0, "reindexed_emails": 0}

    def _require_not_public_demo(feature: str) -> None:
        if is_public_demo:
            raise HTTPException(
                status_code=403,
                detail=(
                    f"Demo build: {feature} is disabled on the public deployment "
                    "so no personal accounts or real emails can be stored."
                ),
            )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/status")
    def system_status() -> dict[str, object]:
        is_live = isinstance(provider, GeminiLLMProvider)
        return {
            "ai_mode": "Live AI" if is_live else "Mock AI",
            "llm_provider": "gemini" if is_live else "mock",
            "embedding_mode": provider.embedding_mode,
            "vector_backend": vstore.backend_name,
            "mcp_enabled": True,
            "public_demo_mode": is_public_demo,
            "chat_rate_limit_per_hour": rate_limit,
            "seeded_emails": len(database.list_emails("household-demo", limit=500)),
            "vector_count": vstore.count("household-demo"),
            "startup_ms": app.state.startup_ms,
        }

    @app.get("/api/households/{household_id}/settings", response_model=HouseholdSettingsModel)
    def get_household_settings(household_id: str) -> HouseholdSettingsModel:
        try:
            return database.get_household_settings(household_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.put("/api/households/{household_id}/settings", response_model=HouseholdSettingsModel)
    def update_household_settings(
        household_id: str, payload: HouseholdSettingsModel
    ) -> HouseholdSettingsModel:
        if payload.household_id != household_id:
            raise HTTPException(status_code=400, detail="Household ID mismatch")
        database.ensure_household(household_id)
        if is_public_demo:
            current = database.get_household_settings(household_id)
            payload = HouseholdSettingsModel(
                household_id=household_id,
                school_name=current.school_name,
                child_grade=payload.child_grade,
                school_timezone=payload.school_timezone,
                parent_timezone=payload.parent_timezone,
                reminder_enabled=payload.reminder_enabled,
                reminder_time=payload.reminder_time,
                senders=current.senders,
            )
        return database.update_household_settings(payload)

    @app.get("/api/households/{household_id}/parents", response_model=list[ParentPublic])
    def list_household_parents(household_id: str) -> list[ParentPublic]:
        database.ensure_household(household_id)
        return database.list_parents(household_id)

    @app.get("/auth/google/start", response_model=OAuthStartResponse)
    def google_oauth_start(household_id: str = Query(...)) -> OAuthStartResponse:
        _require_not_public_demo("Google OAuth sign-in")
        database.ensure_household(household_id)
        state = secrets.token_urlsafe(24)
        database.create_oauth_state(state, household_id)
        return OAuthStartResponse(
            auth_url=gmail_provider.build_auth_url(state),
            state=state,
            scope=GMAIL_READONLY_SCOPE,
        )

    @app.get("/auth/google/callback", response_model=ParentPublic)
    def google_oauth_callback(
        request: Request, code: str = Query(...), state: str = Query(...)
    ):
        _require_not_public_demo("Google OAuth sign-in")
        household_id = database.consume_oauth_state(state)
        if not household_id:
            raise HTTPException(status_code=400, detail="Invalid or expired OAuth state")
        try:
            token_info = gmail_provider.exchange_code(code)
        except ScopeViolationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except AuthExpiredError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

        encrypted = token_cipher.encrypt(
            json.dumps(
                {
                    "access_token": token_info["access_token"],
                    "refresh_token": token_info.get("refresh_token"),
                }
            )
        )
        parent = database.upsert_parent(
            household_id=household_id,
            name=token_info.get("name", "Parent"),
            email=token_info["email"],
            encrypted_token=encrypted,
        )
        if "text/html" in request.headers.get("accept", ""):
            return RedirectResponse(
                url=f"{cfg.frontend_url}/?oauth=connected&parent_id={parent.id}",
                status_code=302,
            )
        return parent

    @app.post(
        "/api/households/{household_id}/parents/{parent_id}/sync",
        response_model=SyncResult,
    )
    def sync_parent(household_id: str, parent_id: str) -> SyncResult:
        _require_not_public_demo("Gmail sync")
        try:
            return sync_parent_gmail(
                db=database,
                llm=provider,
                gmail=gmail_provider,
                cipher=token_cipher,
                household_id=household_id,
                parent_id=parent_id,
                vector_store=vstore,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except AuthExpiredError as exc:
            raise HTTPException(status_code=401, detail=f"auth_expired: {exc}") from exc

    @app.post("/api/households/{household_id}/parents/{parent_id}/disconnect")
    def disconnect_parent(household_id: str, parent_id: str) -> dict[str, bool]:
        _require_not_public_demo("Gmail disconnect")
        try:
            disconnect_parent_gmail(
                db=database,
                gmail=gmail_provider,
                cipher=token_cipher,
                household_id=household_id,
                parent_id=parent_id,
                vector_store=vstore,
            )
            return {"disconnected": True}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/households/{household_id}/items", response_model=list[SchoolItem])
    def list_household_items(
        household_id: str,
        status: ItemStatus | None = Query(default=None),
        apply_grade_filter: bool = Query(default=True),
    ) -> list[SchoolItem]:
        try:
            return database.list_items(
                household_id,
                status=status,
                apply_grade_filter=apply_grade_filter,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.patch("/api/households/{household_id}/items/{item_id}", response_model=SchoolItem)
    def patch_household_item(
        household_id: str, item_id: str, patch: ItemUpdateRequest
    ) -> SchoolItem:
        try:
            return database.update_item(household_id, item_id, patch)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/households/{household_id}/emails", response_model=list[EmailSummary])
    def list_household_emails(household_id: str) -> list[EmailSummary]:
        database.ensure_household(household_id)
        return database.list_emails(household_id)

    @app.get(
        "/api/households/{household_id}/reminders/preview",
        response_model=ReminderDigest,
    )
    def preview_daily_reminder(household_id: str) -> ReminderDigest:
        try:
            return build_daily_reminder(database, household_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/reminders/vapid-public-key")
    def get_vapid_public_key() -> dict[str, object]:
        return {
            "public_key": cfg.vapid_public_key,
            "configured": bool(cfg.vapid_public_key and cfg.vapid_private_key),
        }

    @app.post("/api/households/{household_id}/reminders/push-subscribe")
    def subscribe_push(
        household_id: str, sub: PushSubscriptionRequest
    ) -> dict[str, bool]:
        _require_not_public_demo("Web Push endpoint storage")
        database.ensure_household(household_id)
        database.save_push_subscription(
            household_id, sub.endpoint, sub.p256dh, sub.auth
        )
        return {"subscribed": True}

    @app.post(
        "/api/households/{household_id}/reminders/send",
        response_model=ReminderSendResult,
    )
    def send_reminder_now(household_id: str) -> ReminderSendResult:
        try:
            return send_household_reminder(database, cfg, household_id, is_scheduled=False)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get(
        "/api/households/{household_id}/reminders/deliveries",
        response_model=list[ReminderDeliveryRecord],
    )
    def list_reminder_deliveries(household_id: str) -> list[ReminderDeliveryRecord]:
        database.ensure_household(household_id)
        return database.list_reminder_deliveries(household_id)

    @app.post("/api/households/{household_id}/parents/{parent_id}/simulate-expired")
    def simulate_expired_signin(household_id: str, parent_id: str) -> dict[str, bool]:
        _require_not_public_demo("simulated expired sign-in")
        try:
            database.set_parent_auth_expired(household_id, parent_id, True)
            return {"auth_expired": True}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/households/{household_id}/chat", response_model=ChatResponse)
    def chat_with_school_mail(
        household_id: str, payload: ChatRequest, request: Request
    ) -> ChatResponse:
        allowed, retry_after = chat_limiter.check(_client_ip(request, proxy_hops))
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail=(
                    f"Demo chat rate limit reached ({rate_limit} questions per hour per IP). "
                    f"Please wait {retry_after} seconds before asking another question."
                ),
                headers={"Retry-After": str(retry_after)},
            )
        try:
            return run_mcp_chat(
                db=database,
                llm=provider,
                mcp_manager=mcp_mgr,
                household_id=household_id,
                question=payload.question,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except MCPUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/households/{household_id}/demo/seed")
    def seed_demo(household_id: str) -> dict[str, int]:
        ingested = seed_demo_household(
            database, provider, household_id, vector_store=vstore
        )
        return {"ingested_emails": ingested}

    @app.post("/api/households/{household_id}/emails/ingest", response_model=list[SchoolItem])
    def ingest_sample_email(household_id: str, email: RawEmailInput) -> list[SchoolItem]:
        _require_not_public_demo("custom email ingestion")
        database.ensure_household(household_id)
        return ingest_email(
            database, provider, household_id, email, vector_store=vstore
        )

    return app


app = create_app()
