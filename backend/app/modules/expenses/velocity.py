"""Daily Safe-to-Spend velocity engine with EMI reservation and weekend weighting."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.database import get_conn, local_today_iso


def compute_safe_to_spend(db_path: Path, ref_date_str: str | None = None) -> dict[str, Any]:
    """Compute remaining safe daily spend for the month factoring EMIs and weekend habits."""
    ref_dt = date.fromisoformat(ref_date_str or local_today_iso())
    m_start = date(ref_dt.year, ref_dt.month, 1)
    days_in_month = calendar.monthrange(ref_dt.year, ref_dt.month)[1]
    m_end = date(ref_dt.year, ref_dt.month, days_in_month)
    lookback_start = ref_dt - timedelta(days=60)

    with get_conn(db_path) as conn:
        prof_row = conn.execute(
            "SELECT monthly_income, expense_limit, savings_target, investment_target FROM user_profile WHERE id = 'default'"
        ).fetchone()
        prof = dict(prof_row) if prof_row else {}

        month_rows = conn.execute(
            """
            SELECT spend_date, amount FROM expenses
            WHERE deleted_at IS NULL AND spend_date BETWEEN ? AND ?
            """,
            (m_start.isoformat(), m_end.isoformat()),
        ).fetchall()

        hist_rows = conn.execute(
            """
            SELECT spend_date, SUM(amount) AS day_total FROM expenses
            WHERE deleted_at IS NULL AND spend_date BETWEEN ? AND ?
            GROUP BY spend_date
            """,
            (lookback_start.isoformat(), (ref_dt - timedelta(days=1)).isoformat()),
        ).fetchall()

        loan_rows = conn.execute(
            "SELECT name, emi_amount, due_date FROM loans WHERE deleted_at IS NULL AND emi_amount > 0"
        ).fetchall()

    expense_limit = float(prof.get("expense_limit") or 0.0)
    monthly_income = float(prof.get("monthly_income") or 0.0)
    savings_target = float(prof.get("savings_target") or 0.0)
    investment_target = float(prof.get("investment_target") or 0.0)

    if expense_limit > 0:
        budget_ceiling = expense_limit
        ceiling_source = "expense_limit"
    elif monthly_income > 0 and (savings_target > 0 or investment_target > 0):
        budget_ceiling = max(0.0, monthly_income - savings_target - investment_target)
        ceiling_source = "income_minus_goals"
    else:
        budget_ceiling = 0.0
        ceiling_source = "unconfigured"

    spent_so_far = round(sum(float(r["amount"]) for r in month_rows), 2)

    # Reserve EMIs whose due date falls in the remaining days of this month
    upcoming_emis = 0.0
    upcoming_emi_items: list[dict[str, Any]] = []
    for lr in loan_rows:
        due_str = lr["due_date"]
        emi = float(lr["emi_amount"] or 0.0)
        if not due_str:
            continue
        if ref_dt.isoformat() <= due_str <= m_end.isoformat():
            upcoming_emis += emi
            upcoming_emi_items.append({"name": lr["name"], "emi_amount": round(emi, 2), "due_date": due_str})

    upcoming_emis = round(upcoming_emis, 2)
    headroom = round(budget_ceiling - spent_so_far - upcoming_emis, 2) if budget_ceiling > 0 else 0.0

    days_remaining = max(1, (m_end - ref_dt).days + 1)
    rem_weekdays = 0
    rem_weekends = 0
    cur = ref_dt
    while cur <= m_end:
        if cur.weekday() >= 5:
            rem_weekends += 1
        else:
            rem_weekdays += 1
        cur += timedelta(days=1)

    # Weekend vs weekday spend weighting from trailing 60-day history
    wd_totals = [float(r["day_total"]) for r in hist_rows if date.fromisoformat(r["spend_date"]).weekday() < 5]
    we_totals = [float(r["day_total"]) for r in hist_rows if date.fromisoformat(r["spend_date"]).weekday() >= 5]
    avg_wd = sum(wd_totals) / len(wd_totals) if wd_totals else 0.0
    avg_we = sum(we_totals) / len(we_totals) if we_totals else 0.0

    if len(wd_totals) >= 3 and len(we_totals) >= 2 and avg_wd > 0:
        weekend_weight = round(max(0.7, min(2.0, avg_we / avg_wd)), 2)
    else:
        weekend_weight = 1.0

    total_weight = (rem_weekdays * 1.0) + (rem_weekends * weekend_weight)
    is_weekend_today = ref_dt.weekday() >= 5
    today_weight = weekend_weight if is_weekend_today else 1.0

    if budget_ceiling <= 0:
        base_daily_safe = 0.0
        weighted_safe_today = 0.0
        pace_status = "unconfigured"
    else:
        base_daily_safe = round(max(0.0, headroom / days_remaining), 2)
        weighted_safe_today = round(max(0.0, (headroom / max(1e-6, total_weight)) * today_weight), 2)
        avg_daily_burn = spent_so_far / max(1, ref_dt.day)
        target_daily_pace = max(0.0, (budget_ceiling - upcoming_emis) / days_in_month)
        if headroom < 0:
            pace_status = "over_budget"
        elif target_daily_pace > 0 and avg_daily_burn > target_daily_pace * 1.15:
            pace_status = "caution"
        else:
            pace_status = "on_track"

    return {
        "configured": budget_ceiling > 0,
        "ceiling_source": ceiling_source,
        "budget_ceiling": round(budget_ceiling, 2),
        "spent_so_far": spent_so_far,
        "upcoming_emis": upcoming_emis,
        "upcoming_emi_items": upcoming_emi_items,
        "headroom": headroom,
        "days_remaining": days_remaining,
        "is_weekend_today": is_weekend_today,
        "weekend_weight": weekend_weight,
        "avg_weekday_hist": round(avg_wd, 2),
        "avg_weekend_hist": round(avg_we, 2),
        "base_daily_safe": base_daily_safe,
        "safe_today": weighted_safe_today,
        "pace_status": pace_status,
    }
