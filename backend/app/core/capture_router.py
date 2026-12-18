"""Routes for Quick Capture bar and Today Dashboard summary."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.quick_capture import QuickCaptureRouter
from app.core.snapshots import get_rolling_consistency, refresh_snapshot
from app.database import get_conn, local_today_iso
from app.modules.expenses import service as expense_service
from app.modules.planner import service as planner_service
from app.modules.weird import service as weird_service

router = APIRouter(prefix="/api", tags=["capture-dashboard"])


class QuickCaptureRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


@router.post("/capture")
def quick_capture(payload: QuickCaptureRequest, request: Request) -> dict[str, Any]:
    """Parse and route a 1-line quick capture into Planner, Fitness, Investments, or Weird."""
    qc = QuickCaptureRouter(request.app.state.settings.db_path, request.app.state.crypto)
    try:
        return qc.capture(payload.text, source="app")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/dashboard/today")
def dashboard_today(request: Request, date: str | None = None) -> dict[str, Any]:
    """Aggregate Today Dashboard KPIs across all modules + 30-day rolling consistency."""
    db_path = request.app.state.settings.db_path
    target_date = date or local_today_iso()
    snapshot = refresh_snapshot(db_path, target_date)
    consistency_30 = get_rolling_consistency(db_path, days=30, end_date=target_date)
    planner_today = planner_service.get_today_planner_summary(db_path, target_date=target_date)
    weird_recent = weird_service.list_entries(db_path, request.app.state.crypto, entry_date=target_date)
    trackers = weird_service.list_trackers(db_path)

    with get_conn(db_path) as conn:
        profile_row = conn.execute(
            "SELECT currency, cash_balance, expense_limit, savings_target, investment_target, monthly_income FROM user_profile WHERE id = 'default'"
        ).fetchone()
        currency = profile_row["currency"] if profile_row else "INR"
        cash_balance = round(float(profile_row["cash_balance"] or 0.0), 2) if profile_row else 0.0
        loan_row = conn.execute(
            "SELECT COALESCE(SUM(outstanding_amount), 0.0) AS total_loans FROM loans WHERE deleted_at IS NULL"
        ).fetchone()
        total_loans = round(float(loan_row["total_loans"] or 0.0), 2)

    month_exp = expense_service.get_expense_summary(db_path, timeframe="monthly", anchor_date=target_date)
    portfolio_val = float(snapshot["portfolio_value"])
    total_assets = round(portfolio_val + cash_balance, 2)
    net_worth = round(total_assets - total_loans, 2)

    cal_remaining = round(
        float(snapshot["calories_required"]) - float(snapshot["calories_in"]) + float(snapshot["calories_burned"]),
        1,
    )

    return {
        "date": target_date,
        "currency": currency,
        "snapshot": snapshot,
        "fitness": {
            "required_calories": snapshot["calories_required"],
            "calories_in": snapshot["calories_in"],
            "calories_burned": snapshot["calories_burned"],
            "remaining_calories": cal_remaining,
        },
        "planner": planner_today,
        "weird": {
            "today_entries": weird_recent,
            "pinned_trackers": [t for t in trackers if t["pinned"]],
        },
        "investments": {
            "portfolio_value": portfolio_val,
        },
        "wealth": {
            "portfolio_value": portfolio_val,
            "cash_balance": cash_balance,
            "total_assets": total_assets,
            "total_loans": total_loans,
            "net_worth": net_worth,
        },
        "expenses": {
            "today_spent": float(snapshot.get("expenses_today") or 0.0),
            "month_spent": month_exp["total_spent"],
            "month_limit": month_exp["targets"]["period_limit"],
            "month_limit_pct": month_exp["targets"]["limit_used_pct"],
            "month_invested": month_exp["targets"]["period_invested"],
            "investment_target": month_exp["targets"]["period_investment_target"],
            "estimated_savings": month_exp["targets"]["estimated_savings"],
            "savings_target": month_exp["targets"]["period_savings_target"],
            "velocity": month_exp["velocity"],
        },
        "consistency_30d": consistency_30,
    }
