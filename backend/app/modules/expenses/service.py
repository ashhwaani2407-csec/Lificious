"""Expense tracking, user-created categories/tags, timeframe aggregation, and loans."""

from __future__ import annotations

import calendar
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.core.snapshots import refresh_snapshot
from app.database import get_conn, local_today_iso, utc_now_iso, uuid7
from app.modules.expenses.velocity import compute_safe_to_spend

CATEGORY_PALETTE = [
    "#6366f1",
    "#06b6d4",
    "#10b981",
    "#f59e0b",
    "#f43f5e",
    "#a855f7",
    "#14b8a6",
    "#ec4899",
    "#3b82f6",
    "#84cc16",
]


def _serialize_expense(row: Any) -> dict[str, Any]:
    d = dict(row)
    d["tags"] = json.loads(d.pop("tags_json") or "[]")
    return d


def list_categories(db_path: Path) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM expense_categories WHERE deleted_at IS NULL ORDER BY name ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def create_category(db_path: Path, name: str, color: str | None = None) -> dict[str, Any]:
    clean = name.strip()
    if not clean:
        raise ValueError("Category name cannot be empty")
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM expense_categories WHERE LOWER(name) = LOWER(?)",
            (clean,),
        ).fetchone()
        if existing:
            chosen_color = color or existing["color"]
            conn.execute(
                "UPDATE expense_categories SET name = ?, color = ?, deleted_at = NULL, updated_at = ? WHERE id = ?",
                (clean, chosen_color, now, existing["id"]),
            )
            row = conn.execute("SELECT * FROM expense_categories WHERE id = ?", (existing["id"],)).fetchone()
            return dict(row)

        count = conn.execute("SELECT COUNT(*) FROM expense_categories").fetchone()[0]
        chosen_color = color or CATEGORY_PALETTE[count % len(CATEGORY_PALETTE)]
        cid = uuid7()
        conn.execute(
            """
            INSERT INTO expense_categories (id, name, color, created_at, updated_at, deleted_at)
            VALUES (?, ?, ?, ?, ?, NULL)
            """,
            (cid, clean, chosen_color, now, now),
        )
        row = conn.execute("SELECT * FROM expense_categories WHERE id = ?", (cid,)).fetchone()
    return dict(row)


def delete_category(db_path: Path, category_id: str) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE expense_categories SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (now, now, category_id),
        )
        return cur.rowcount > 0


def list_expenses(
    db_path: Path,
    start_date: str | None = None,
    end_date: str | None = None,
    category: str | None = None,
    tag: str | None = None,
) -> list[dict[str, Any]]:
    clauses = ["deleted_at IS NULL"]
    params: list[Any] = []
    if start_date and end_date:
        clauses.append("spend_date BETWEEN ? AND ?")
        params.extend([start_date, end_date])
    elif start_date:
        clauses.append("spend_date >= ?")
        params.append(start_date)
    if category:
        clauses.append("LOWER(category) = LOWER(?)")
        params.append(category.strip())

    where = " AND ".join(clauses)
    with get_conn(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM expenses WHERE {where} ORDER BY spend_date DESC, created_at DESC",
            params,
        ).fetchall()
    items = [_serialize_expense(r) for r in rows]
    if tag:
        needle = tag.strip().lower()
        items = [i for i in items if needle in [t.lower() for t in i["tags"]]]
    return items


def create_expense(db_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    eid = uuid7()
    spend_date = data.get("spend_date") or local_today_iso()
    category = data["category"].strip()
    if not category:
        raise ValueError("Category is required")
    clean_tags = sorted({t.strip() for t in (data.get("tags") or []) if t.strip()})

    # Auto-register category in user's category list if new
    create_category(db_path, category)

    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO expenses (
                id, spend_date, amount, category, tags_json, notes,
                created_at, updated_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                eid,
                spend_date,
                float(data["amount"]),
                category,
                json.dumps(clean_tags),
                data.get("notes", "").strip(),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM expenses WHERE id = ?", (eid,)).fetchone()
        created = _serialize_expense(row)

    refresh_snapshot(db_path, spend_date)
    return created


def delete_expense(db_path: Path, expense_id: str) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT spend_date FROM expenses WHERE id = ? AND deleted_at IS NULL",
            (expense_id,),
        ).fetchone()
        if not row:
            return False
        conn.execute(
            "UPDATE expenses SET deleted_at = ?, updated_at = ? WHERE id = ?",
            (now, now, expense_id),
        )
        spend_date = row["spend_date"]
    refresh_snapshot(db_path, spend_date)
    return True


def _timeframe_bounds(timeframe: str, anchor: date) -> tuple[date, date, float]:
    tf = timeframe.lower()
    if tf == "weekly":
        start = anchor - timedelta(days=anchor.weekday())
        end = start + timedelta(days=6)
        return start, end, 7.0 / 30.437
    if tf == "yearly":
        start = date(anchor.year, 1, 1)
        end = date(anchor.year, 12, 31)
        return start, end, 12.0
    # default monthly
    start = date(anchor.year, anchor.month, 1)
    last_day = calendar.monthrange(anchor.year, anchor.month)[1]
    end = date(anchor.year, anchor.month, last_day)
    return start, end, 1.0


def get_expense_summary(
    db_path: Path,
    timeframe: str = "monthly",
    anchor_date: str | None = None,
) -> dict[str, Any]:
    anchor = date.fromisoformat(anchor_date or local_today_iso())
    start_dt, end_dt, month_scale = _timeframe_bounds(timeframe, anchor)
    start_iso, end_iso = start_dt.isoformat(), end_dt.isoformat()

    expenses = list_expenses(db_path, start_date=start_iso, end_date=end_iso)
    categories = list_categories(db_path)
    cat_color_map = {c["name"].lower(): c["color"] for c in categories}

    total_spent = round(sum(float(e["amount"]) for e in expenses), 2)
    cat_totals: dict[str, dict[str, Any]] = defaultdict(lambda: {"amount": 0.0, "count": 0, "name": ""})
    tag_totals: dict[str, dict[str, Any]] = defaultdict(lambda: {"amount": 0.0, "count": 0})
    day_totals: dict[str, float] = defaultdict(float)
    month_totals: dict[str, float] = defaultdict(float)

    for e in expenses:
        amt = float(e["amount"])
        c_key = e["category"].lower()
        cat_totals[c_key]["name"] = e["category"]
        cat_totals[c_key]["amount"] += amt
        cat_totals[c_key]["count"] += 1

        for t in e["tags"]:
            tag_totals[t]["amount"] += amt
            tag_totals[t]["count"] += 1

        day_totals[e["spend_date"]] += amt
        month_totals[e["spend_date"][:7]] += amt

    by_category = []
    for idx, (c_key, info) in enumerate(sorted(cat_totals.items(), key=lambda kv: kv[1]["amount"], reverse=True)):
        amt = round(info["amount"], 2)
        by_category.append({
            "category": info["name"],
            "color": cat_color_map.get(c_key, CATEGORY_PALETTE[idx % len(CATEGORY_PALETTE)]),
            "total_amount": amt,
            "count": info["count"],
            "share_pct": round((amt / total_spent * 100.0) if total_spent > 0 else 0.0, 2),
        })

    by_tag = [
        {"tag": t, "total_amount": round(info["amount"], 2), "count": info["count"]}
        for t, info in sorted(tag_totals.items(), key=lambda kv: kv[1]["amount"], reverse=True)
    ]

    trend_series: list[dict[str, Any]] = []
    if timeframe == "yearly":
        for m in range(1, 13):
            ym = f"{anchor.year}-{m:02d}"
            trend_series.append({"label": calendar.month_abbr[m], "amount": round(month_totals.get(ym, 0.0), 2)})
    else:
        cur = start_dt
        while cur <= end_dt:
            iso = cur.isoformat()
            lbl = cur.strftime("%a") if timeframe == "weekly" else str(cur.day)
            trend_series.append({"label": lbl, "date": iso, "amount": round(day_totals.get(iso, 0.0), 2)})
            cur += timedelta(days=1)

    with get_conn(db_path) as conn:
        prof_row = conn.execute("SELECT * FROM user_profile WHERE id = 'default'").fetchone()
        prof = dict(prof_row) if prof_row else {}
        inv_row = conn.execute(
            """
            SELECT COALESCE(SUM(quantity * unit_price + fees), 0.0) AS invested
            FROM investment_transactions
            WHERE deleted_at IS NULL AND tx_type = 'buy' AND tx_date BETWEEN ? AND ?
            """,
            (start_iso, end_iso),
        ).fetchone()
        period_invested = round(float(inv_row["invested"] or 0.0), 2)

        loan_row = conn.execute(
            "SELECT COALESCE(SUM(outstanding_amount), 0.0) AS total_loans FROM loans WHERE deleted_at IS NULL"
        ).fetchone()
        total_loans = round(float(loan_row["total_loans"] or 0.0), 2)

    monthly_limit = float(prof.get("expense_limit") or 0.0)
    monthly_savings_target = float(prof.get("savings_target") or 0.0)
    monthly_inv_target = float(prof.get("investment_target") or 0.0)
    monthly_income = float(prof.get("monthly_income") or 0.0)
    cash_balance = float(prof.get("cash_balance") or 0.0)

    period_limit = round(monthly_limit * month_scale, 2)
    period_savings_target = round(monthly_savings_target * month_scale, 2)
    period_inv_target = round(monthly_inv_target * month_scale, 2)
    period_income = round(monthly_income * month_scale, 2)

    estimated_savings = round(period_income - total_spent, 2) if period_income > 0 else 0.0
    limit_pct = round((total_spent / period_limit * 100.0), 1) if period_limit > 0 else 0.0
    inv_pct = round((period_invested / period_inv_target * 100.0), 1) if period_inv_target > 0 else 0.0
    sav_pct = round((max(0.0, estimated_savings) / period_savings_target * 100.0), 1) if period_savings_target > 0 else 0.0

    days_in_period = max(1, (end_dt - start_dt).days + 1)

    # Top 3 individual spends and top 3 categories in active period
    top_categories = by_category[:3]
    top_expenses = sorted(expenses, key=lambda x: float(x["amount"]), reverse=True)[:3]

    # Previous month & Yearly comparisons anchored to anchor_date
    cur_m_start = date(anchor.year, anchor.month, 1)
    cur_m_end = date(anchor.year, anchor.month, calendar.monthrange(anchor.year, anchor.month)[1])
    prev_m_end = cur_m_start - timedelta(days=1)
    prev_m_start = date(prev_m_end.year, prev_m_end.month, 1)

    cur_y_start = date(anchor.year, 1, 1)
    cur_y_end = date(anchor.year, 12, 31)
    prev_y_start = date(anchor.year - 1, 1, 1)
    prev_y_end = date(anchor.year - 1, 12, 31)

    cur_month_exps = list_expenses(db_path, start_date=cur_m_start.isoformat(), end_date=cur_m_end.isoformat())
    prev_month_exps = list_expenses(db_path, start_date=prev_m_start.isoformat(), end_date=prev_m_end.isoformat())
    cur_year_exps = list_expenses(db_path, start_date=cur_y_start.isoformat(), end_date=cur_y_end.isoformat())
    prev_year_exps = list_expenses(db_path, start_date=prev_y_start.isoformat(), end_date=prev_y_end.isoformat())

    cur_month_total = round(sum(float(e["amount"]) for e in cur_month_exps), 2)
    prev_month_total = round(sum(float(e["amount"]) for e in prev_month_exps), 2)
    cur_year_total = round(sum(float(e["amount"]) for e in cur_year_exps), 2)
    prev_year_total = round(sum(float(e["amount"]) for e in prev_year_exps), 2)

    mom_delta = round(cur_month_total - prev_month_total, 2)
    mom_pct = round((mom_delta / prev_month_total) * 100.0, 1) if prev_month_total > 0 else None

    yoy_delta = round(cur_year_total - prev_year_total, 2)
    yoy_pct = round((yoy_delta / prev_year_total) * 100.0, 1) if prev_year_total > 0 else None

    # Average monthly spend across months so far in anchor's year (1..anchor.month)
    year_monthly_avg = round(cur_year_total / max(1, anchor.month), 2)
    month_vs_year_avg_delta = round(cur_month_total - year_monthly_avg, 2)
    month_vs_year_avg_pct = round((month_vs_year_avg_delta / year_monthly_avg) * 100.0, 1) if year_monthly_avg > 0 else None

    prev_cat_totals: dict[str, float] = defaultdict(float)
    for e in prev_month_exps:
        prev_cat_totals[e["category"].lower()] += float(e["amount"])

    year_cat_totals: dict[str, float] = defaultdict(float)
    for e in cur_year_exps:
        year_cat_totals[e["category"].lower()] += float(e["amount"])

    top_category_drivers = []
    for c in top_categories:
        ckey = c["category"].lower()
        pm_val = round(prev_cat_totals.get(ckey, 0.0), 2)
        yr_val = round(year_cat_totals.get(ckey, 0.0), 2)
        c_mom_delta = round(c["total_amount"] - pm_val, 2)
        c_mom_pct = round((c_mom_delta / pm_val) * 100.0, 1) if pm_val > 0 else None
        top_category_drivers.append({
            **c,
            "prev_month_amount": pm_val,
            "yearly_amount": yr_val,
            "mom_delta": c_mom_delta,
            "mom_pct": c_mom_pct,
        })

    return {
        "timeframe": timeframe,
        "period_start": start_iso,
        "period_end": end_iso,
        "total_spent": total_spent,
        "expense_count": len(expenses),
        "avg_per_day": round(total_spent / days_in_period, 2),
        "by_category": by_category,
        "top_categories": top_category_drivers,
        "top_expenses": top_expenses,
        "comparisons": {
            "current_month_label": cur_m_start.strftime("%b %Y"),
            "current_month_total": cur_month_total,
            "previous_month_label": prev_m_start.strftime("%b %Y"),
            "previous_month_total": prev_month_total,
            "mom_delta": mom_delta,
            "mom_delta_pct": mom_pct,
            "current_year": anchor.year,
            "current_year_total": cur_year_total,
            "previous_year": anchor.year - 1,
            "previous_year_total": prev_year_total,
            "yoy_delta": yoy_delta,
            "yoy_delta_pct": yoy_pct,
            "year_monthly_avg": year_monthly_avg,
            "month_vs_year_avg_delta": month_vs_year_avg_delta,
            "month_vs_year_avg_pct": month_vs_year_avg_pct,
        },
        "by_tag": by_tag,
        "trend_series": trend_series,
        "expenses": expenses,
        "velocity": compute_safe_to_spend(db_path, anchor.isoformat()),
        "targets": {
            "monthly_income": monthly_income,
            "cash_balance": cash_balance,
            "expense_limit": monthly_limit,
            "savings_target": monthly_savings_target,
            "investment_target": monthly_inv_target,
            "period_limit": period_limit,
            "limit_remaining": round(period_limit - total_spent, 2) if period_limit > 0 else 0.0,
            "limit_used_pct": limit_pct,
            "period_invested": period_invested,
            "period_investment_target": period_inv_target,
            "investment_progress_pct": inv_pct,
            "period_income": period_income,
            "estimated_savings": estimated_savings,
            "period_savings_target": period_savings_target,
            "savings_progress_pct": sav_pct,
            "total_loans_outstanding": total_loans,
        },
    }


def list_loans(db_path: Path) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM loans WHERE deleted_at IS NULL ORDER BY outstanding_amount DESC, created_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def create_loan(db_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    lid = uuid7()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO loans (
                id, name, lender, principal_amount, outstanding_amount,
                interest_rate, emi_amount, due_date, notes,
                created_at, updated_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                lid,
                data["name"].strip(),
                data.get("lender", "").strip(),
                float(data.get("principal_amount", data["outstanding_amount"])),
                float(data["outstanding_amount"]),
                float(data.get("interest_rate", 0.0)),
                float(data.get("emi_amount", 0.0)),
                data.get("due_date"),
                data.get("notes", "").strip(),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM loans WHERE id = ?", (lid,)).fetchone()
        created = dict(row)
    refresh_snapshot(db_path)
    return created


def update_loan(db_path: Path, loan_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    fields = dict(updates)
    fields["updated_at"] = now
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    with get_conn(db_path) as conn:
        cur = conn.execute(
            f"UPDATE loans SET {set_clause} WHERE id = ? AND deleted_at IS NULL",
            [*fields.values(), loan_id],
        )
        if cur.rowcount == 0:
            raise KeyError("Loan not found")
        row = conn.execute("SELECT * FROM loans WHERE id = ?", (loan_id,)).fetchone()
        updated = dict(row)
    refresh_snapshot(db_path)
    return updated


def delete_loan(db_path: Path, loan_id: str) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE loans SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (now, now, loan_id),
        )
        ok = cur.rowcount > 0
    if ok:
        refresh_snapshot(db_path)
    return ok
