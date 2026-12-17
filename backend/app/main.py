from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .db import Database
from .extractor import ingest_email
from .llm import GeminiLLMProvider, LLMProvider, MockLLMProvider
from .models import (
    HouseholdSettingsModel,
    ItemStatus,
    ItemUpdateRequest,
    RawEmailInput,
    SchoolItem,
)


def create_llm_provider() -> LLMProvider:
    settings = get_settings()
    if settings.llm_provider.lower() == "gemini" and settings.gemini_api_key:
        return GeminiLLMProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            embedding_model=settings.gemini_embedding_model,
        )
    return MockLLMProvider()


def create_app(
    db: Database | None = None,
    llm: LLMProvider | None = None,
) -> FastAPI:
    cfg = get_settings()
    database = db or Database(cfg.db_path)
    database.ensure_household("household-demo")
    provider = llm or create_llm_provider()

    app = FastAPI(title="School Post API", version="0.3.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[cfg.frontend_url, "http://localhost:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.db = database
    app.state.llm = provider

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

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
        return database.update_household_settings(payload)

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

    @app.post("/api/households/{household_id}/emails/ingest", response_model=list[SchoolItem])
    def ingest_sample_email(household_id: str, email: RawEmailInput) -> list[SchoolItem]:
        database.ensure_household(household_id)
        return ingest_email(database, provider, household_id, email)

    return app


app = create_app()
