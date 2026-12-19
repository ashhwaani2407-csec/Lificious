"""Wishlist service: organized goals, cooling-off guardrail, affordability, and stock watchlist."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from app.database import get_conn, local_today_iso, utc_now_iso, uuid7
from app.modules.expenses import service as expense_service
from app.modules.investments.price_provider import MarketPriceProvider


def _enrich_item(
    row: dict[str, Any],
    cash_balance: float,
    monthly_surplus: float,
    today_dt: date,
) -> dict[str, Any]:
    d = dict(row)
    d["tags"] = json.loads(d.pop("tags_json") or "[]")
    cost = float(d.get("estimated_cost") or 0.0)
    saved = float(d.get("saved_amount") or 0.0)
    remaining_needed = max(0.0, round(cost - saved, 2))
    funded_pct = round(min(100.0, (saved / cost) * 100.0), 1) if cost > 0 else 100.0

    # Cooling-off countdown (helps prevent impulse purchases)
    created_dt = datetime.fromisoformat(d["created_at"]).astimezone().date()
    days_since_added = max(0, (today_dt - created_dt).days)
    cool_days = int(d.get("cooling_off_days") or 0)
    cooling_days_left = max(0, cool_days - days_since_added) if d["category"] == "purchase" and d["status"] == "active" else 0

    # Affordability estimate
    affordable_now = remaining_needed <= cash_balance if cost > 0 else True
    months_to_fund = round(remaining_needed / monthly_surplus, 1) if (remaining_needed > 0 and monthly_surplus > 0) else None

    # Stock Watchlist target buy alert
    cur_p = d.get("current_market_price")
    tgt_p = d.get("target_buy_price")
    pct_away = None
    buy_zone_hit = False
    if cur_p is not None and tgt_p is not None and float(tgt_p) > 0:
        pct_away = round(((float(cur_p) - float(tgt_p)) / float(tgt_p)) * 100.0, 2)
        buy_zone_hit = float(cur_p) <= float(tgt_p)

    d.update({
        "remaining_needed": remaining_needed,
        "funded_pct": funded_pct,
        "cooling_days_left": cooling_days_left,
        "affordable_now": affordable_now,
        "months_to_fund": months_to_fund,
        "pct_away_from_target": pct_away,
        "buy_zone_hit": buy_zone_hit,
    })
    return d


def list_wishlist(
    db_path: Path,
    category: str | None = None,
    status: str | None = None,
    exclude_stocks: bool = False,
) -> dict[str, Any]:
    """List wishlist items enriched with affordability, cooling-off, and stock alerts."""
    today_dt = date.today()
    clauses = ["deleted_at IS NULL"]
    params: list[Any] = []
    if exclude_stocks:
        clauses.append("category != 'stock'")
    if category:
        clauses.append("category = ?")
        params.append(category)
    if status:
        clauses.append("status = ?")
        params.append(status)

    summary_clause = "deleted_at IS NULL AND category != 'stock'" if exclude_stocks else "deleted_at IS NULL"

    with get_conn(db_path) as conn:
        prof = dict(
            conn.execute(
                "SELECT cash_balance, monthly_income, expense_limit, currency FROM user_profile WHERE id = 'default'"
            ).fetchone()
            or {}
        )
        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT * FROM wishlist_items
                WHERE {' AND '.join(clauses)}
                ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'ready' THEN 1 ELSE 2 END ASC,
                         CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END ASC,
                         created_at DESC
                """,
                params,
            ).fetchall()
        ]
        all_active = [
            dict(r)
            for r in conn.execute(
                f"SELECT category, estimated_cost, saved_amount, status FROM wishlist_items WHERE {summary_clause}"
            ).fetchall()
        ]

    cash_balance = float(prof.get("cash_balance") or 0.0)
    monthly_income = float(prof.get("monthly_income") or 0.0)
    expense_limit = float(prof.get("expense_limit") or 0.0)
    monthly_surplus = max(0.0, monthly_income - expense_limit) if monthly_income > 0 else 0.0

    items = [_enrich_item(r, cash_balance, monthly_surplus, today_dt) for r in rows]

    active_only = [a for a in all_active if a["status"] != "fulfilled"]
    total_target_cost = round(sum(float(a["estimated_cost"] or 0.0) for a in active_only), 2)
    total_saved = round(sum(float(a["saved_amount"] or 0.0) for a in active_only), 2)
    by_cat: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "cost": 0.0, "saved": 0.0})
    for a in active_only:
        c = a["category"]
        by_cat[c]["count"] += 1
        by_cat[c]["cost"] += float(a["estimated_cost"] or 0.0)
        by_cat[c]["saved"] += float(a["saved_amount"] or 0.0)

    return {
        "currency": prof.get("currency") or "INR",
        "cash_balance": round(cash_balance, 2),
        "monthly_surplus": round(monthly_surplus, 2),
        "items": items,
        "summary": {
            "active_count": len(active_only),
            "fulfilled_count": sum(1 for a in all_active if a["status"] == "fulfilled"),
            "buy_zone_alerts": sum(1 for i in items if i["buy_zone_hit"] and i["status"] != "fulfilled"),
            "total_target_cost": total_target_cost,
            "total_saved": total_saved,
            "overall_funded_pct": round((total_saved / total_target_cost) * 100.0, 1) if total_target_cost > 0 else 0.0,
            "by_category": [
                {"category": k, "count": v["count"], "cost": round(v["cost"], 2), "saved": round(v["saved"], 2)}
                for k, v in sorted(by_cat.items())
            ],
        },
    }


def create_wish(db_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    wid = uuid7()
    clean_tags = sorted({t.strip().lower() for t in (data.get("tags") or []) if t.strip()})
    symbol = (data.get("symbol") or "").strip().upper()
    est_cost = float(data.get("estimated_cost") or 0.0)
    target_price = data.get("target_buy_price")
    if est_cost == 0.0 and target_price:
        est_cost = float(target_price)

    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO wishlist_items (
                id, title, category, priority, status, estimated_cost, saved_amount,
                symbol, target_buy_price, current_market_price, last_price_at,
                target_date, url, tags_json, notes, cooling_off_days,
                created_at, updated_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                wid,
                data["title"].strip(),
                data.get("category", "purchase"),
                data.get("priority", "medium"),
                data.get("status", "active"),
                est_cost,
                float(data.get("saved_amount") or 0.0),
                symbol,
                float(target_price) if target_price is not None else None,
                float(data["current_market_price"]) if data.get("current_market_price") is not None else None,
                data.get("target_date"),
                (data.get("url") or "").strip(),
                json.dumps(clean_tags),
                (data.get("notes") or "").strip(),
                int(data.get("cooling_off_days", 3)),
                now,
                now,
            ),
        )
        row = dict(conn.execute("SELECT * FROM wishlist_items WHERE id = ?", (wid,)).fetchone())
    return _enrich_item(row, 0.0, 0.0, date.today())


def update_wish(db_path: Path, wish_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    fields = dict(updates)
    if "tags" in fields:
        fields["tags_json"] = json.dumps(sorted({t.strip().lower() for t in (fields.pop("tags") or []) if t.strip()}))
    if "symbol" in fields and fields["symbol"] is not None:
        fields["symbol"] = fields["symbol"].strip().upper()
    if fields.get("status") == "fulfilled":
        fields["fulfilled_at"] = now
    fields["updated_at"] = now
    set_clause = ", ".join(f"{k} = ?" for k in fields)

    with get_conn(db_path) as conn:
        cur = conn.execute(
            f"UPDATE wishlist_items SET {set_clause} WHERE id = ? AND deleted_at IS NULL",
            [*fields.values(), wish_id],
        )
        if cur.rowcount == 0:
            raise KeyError("Wishlist item not found")
        row = dict(conn.execute("SELECT * FROM wishlist_items WHERE id = ?", (wish_id,)).fetchone())
    return _enrich_item(row, 0.0, 0.0, date.today())


def add_savings(db_path: Path, wish_id: str, amount: float) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM wishlist_items WHERE id = ? AND deleted_at IS NULL", (wish_id,)).fetchone()
        if not row:
            raise KeyError("Wishlist item not found")
        next_saved = max(0.0, round(float(row["saved_amount"] or 0.0) + float(amount), 2))
        next_status = "ready" if (float(row["estimated_cost"] or 0.0) > 0 and next_saved >= float(row["estimated_cost"])) else row["status"]
        conn.execute(
            "UPDATE wishlist_items SET saved_amount = ?, status = ?, updated_at = ? WHERE id = ?",
            (next_saved, next_status, now, wish_id),
        )
        updated = dict(conn.execute("SELECT * FROM wishlist_items WHERE id = ?", (wish_id,)).fetchone())
    return _enrich_item(updated, 0.0, 0.0, date.today())


def fulfill_wish(
    db_path: Path,
    wish_id: str,
    log_expense: bool = False,
    expense_category: str = "Wishlist",
    spend_amount: float | None = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM wishlist_items WHERE id = ? AND deleted_at IS NULL", (wish_id,)).fetchone()
        if not row:
            raise KeyError("Wishlist item not found")
        item = dict(row)
        conn.execute(
            "UPDATE wishlist_items SET status = 'fulfilled', fulfilled_at = ?, updated_at = ? WHERE id = ?",
            (now, now, wish_id),
        )
        updated = dict(conn.execute("SELECT * FROM wishlist_items WHERE id = ?", (wish_id,)).fetchone())

    logged_expense = None
    if log_expense:
        amt = float(spend_amount if spend_amount is not None else item["estimated_cost"])
        if amt > 0:
            logged_expense = expense_service.create_expense(
                db_path,
                {
                    "spend_date": local_today_iso(),
                    "amount": amt,
                    "category": expense_category.strip() or "Wishlist",
                    "tags": ["wishlist"],
                    "notes": item["title"],
                },
            )
    return {"item": _enrich_item(updated, 0.0, 0.0, date.today()), "logged_expense": logged_expense}


def refresh_stock_watchlist(db_path: Path) -> dict[str, Any]:
    now = utc_now_iso()
    updated: list[str] = []
    skipped: list[str] = []
    with get_conn(db_path) as conn:
        prof = conn.execute("SELECT tax_country, currency FROM user_profile WHERE id = 'default'").fetchone()
        country = (prof["tax_country"] if prof else "IN") or "IN"
        ccy = (prof["currency"] if prof else "INR") or "INR"
        rows = conn.execute(
            """
            SELECT id, symbol FROM wishlist_items
            WHERE deleted_at IS NULL AND category = 'stock' AND symbol != '' AND status != 'fulfilled'
            """
        ).fetchall()
        for r in rows:
            price = MarketPriceProvider.fetch_price(r["symbol"], currency=ccy, tax_category="equity", country_code=country)
            if price is not None:
                conn.execute(
                    "UPDATE wishlist_items SET current_market_price = ?, last_price_at = ?, updated_at = ? WHERE id = ?",
                    (price, now, now, r["id"]),
                )
                updated.append(r["symbol"])
            else:
                skipped.append(r["symbol"])
    return {"updated": updated, "skipped": skipped}


def delete_wish(db_path: Path, wish_id: str) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE wishlist_items SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (now, now, wish_id),
        )
        return cur.rowcount > 0
