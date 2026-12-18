"""FastAPI routes for Weekly Review, Correlations, and Personal Bot Webhook."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.nl_copilot import answer_query
from app.core.quick_capture import QuickCaptureRouter
from app.database import get_conn
from app.modules.intelligence import service
from app.modules.intelligence.anomalies import detect_anomalies

router = APIRouter(prefix="/api", tags=["intelligence"])


class ReflectionUpdate(BaseModel):
    reflection_notes: str


class BotIngestRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    sender: str = "telegram"


class CopilotQueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    date: str | None = None


@router.get("/intelligence/weekly-review/current")
def current_weekly_review(request: Request, end_date: str | None = None) -> dict[str, Any]:
    return service.generate_weekly_review(request.app.state.settings.db_path, end_date=end_date)


@router.get("/intelligence/weekly-reviews")
def list_reviews(request: Request) -> list[dict[str, Any]]:
    return service.list_weekly_reviews(request.app.state.settings.db_path)


@router.patch("/intelligence/weekly-reviews/{review_id}")
def save_reflection(review_id: str, payload: ReflectionUpdate, request: Request) -> dict[str, Any]:
    try:
        return service.update_weekly_reflection(
            request.app.state.settings.db_path, review_id, payload.reflection_notes
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/intelligence/correlations")
def get_correlations(request: Request, days: int = 30, end_date: str | None = None) -> dict[str, Any]:
    if days < 3 or days > 365:
        raise HTTPException(status_code=400, detail="days must be between 3 and 365")
    return service.compute_correlations(
        request.app.state.settings.db_path, days=days, end_date=end_date
    )


@router.get("/intelligence/anomalies")
def get_anomalies(request: Request, days: int = 90, end_date: str | None = None) -> dict[str, Any]:
    if days < 14 or days > 365:
        raise HTTPException(status_code=400, detail="days must be between 14 and 365")
    return detect_anomalies(
        request.app.state.settings.db_path, days=days, end_date=end_date
    )


@router.post("/copilot/query")
def copilot_query(payload: CopilotQueryRequest, request: Request) -> dict[str, Any]:
    """Answer natural-language analytical questions safely over local data."""
    try:
        return answer_query(
            request.app.state.settings.db_path, payload.query, ref_date_str=payload.date
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/ingest/bot")
def bot_webhook_ingest(
    payload: BotIngestRequest,
    request: Request,
    x_bot_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """Authenticated webhook endpoint for personal Telegram/WhatsApp quick capture."""
    db_path = request.app.state.settings.db_path
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT bot_secret FROM user_profile WHERE id = 'default'").fetchone()
        expected_secret = row["bot_secret"] if row else ""

    if not expected_secret or x_bot_secret != expected_secret:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Bot-Secret header")

    qc = QuickCaptureRouter(db_path, request.app.state.crypto)
    try:
        return qc.capture(payload.text, source=f"bot:{payload.sender}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
