"""Stock Watchlists & Price Alerts service (separated from general Wishlist items)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.database import get_conn, utc_now_iso, uuid7
from app.modules.investments.price_provider import MarketPriceProvider


def _evaluate_alert(alert: dict[str, Any], current_price: float | None) -> dict[str, Any]:
    d = dict(alert)
    d["is_active"] = bool(d.get("is_active", 1))
    tgt = float(d["target_price"])
    cond = d.get("condition", "below")
    triggered = False
    pct_away = None
    if current_price is not None and tgt > 0:
        cur = float(current_price)
        pct_away = round(((cur - tgt) / tgt) * 100.0, 2)
        if d["is_active"]:
            triggered = cur <= tgt if cond == "below" else cur >= tgt
    d["triggered"] = triggered
    d["pct_away"] = pct_away
    return d


def _ensure_default_watchlist(conn: Any) -> str:
    row = conn.execute(
        "SELECT id FROM stock_watchlists WHERE deleted_at IS NULL ORDER BY created_at ASC LIMIT 1"
    ).fetchone()
    if row:
        return str(row["id"])
    now = utc_now_iso()
    wid = uuid7()
    conn.execute(
        """
        INSERT INTO stock_watchlists (id, name, description, color, created_at, updated_at, deleted_at)
        VALUES (?, 'Core Watchlist', 'Primary equities & alert targets', '#10b981', ?, ?, NULL)
        """,
        (wid, now, now),
    )
    return wid


def list_stock_watchlists(db_path: Path) -> dict[str, Any]:
    """Return all stock watchlists, nested stocks, price alerts, and triggered summary."""
    with get_conn(db_path) as conn:
        _ensure_default_watchlist(conn)
        prof = conn.execute("SELECT currency, tax_country FROM user_profile WHERE id = 'default'").fetchone()
        currency = (prof["currency"] if prof else "INR") or "INR"
        watchlists = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM stock_watchlists WHERE deleted_at IS NULL ORDER BY created_at ASC"
            ).fetchall()
        ]
        items = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM stock_watchlist_items WHERE deleted_at IS NULL ORDER BY symbol ASC"
            ).fetchall()
        ]
        alerts = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM stock_alerts WHERE deleted_at IS NULL ORDER BY target_price ASC"
            ).fetchall()
        ]

    alerts_by_item: dict[str, list[dict[str, Any]]] = {}
    items_by_id = {it["id"]: it for it in items}
    for al in alerts:
        parent = items_by_id.get(al["stock_item_id"])
        cur_p = float(parent["current_price"]) if (parent and parent.get("current_price") is not None) else None
        ev = _evaluate_alert(al, cur_p)
        alerts_by_item.setdefault(al["stock_item_id"], []).append(ev)

    items_by_wl: dict[str, list[dict[str, Any]]] = {}
    total_triggered = 0
    total_alerts = 0
    triggered_list: list[dict[str, Any]] = []

    for it in items:
        it["tags"] = json.loads(it.pop("tags_json") or "[]")
        it_alerts = alerts_by_item.get(it["id"], [])
        it["alerts"] = it_alerts
        trig_here = [a for a in it_alerts if a["triggered"]]
        it["triggered_count"] = len(trig_here)
        total_alerts += len(it_alerts)
        total_triggered += len(trig_here)
        for a in trig_here:
            triggered_list.append({
                "alert_id": a["id"],
                "watchlist_id": it["watchlist_id"],
                "symbol": it["symbol"],
                "company_name": it["company_name"] or it["symbol"],
                "condition": a["condition"],
                "target_price": a["target_price"],
                "current_price": it["current_price"],
                "label": a["label"],
                "pct_away": a["pct_away"],
            })
        items_by_wl.setdefault(it["watchlist_id"], []).append(it)

    enriched_wls: list[dict[str, Any]] = []
    for wl in watchlists:
        wl_items = items_by_wl.get(wl["id"], [])
        wl["stocks"] = wl_items
        wl["stock_count"] = len(wl_items)
        wl["triggered_count"] = sum(i["triggered_count"] for i in wl_items)
        enriched_wls.append(wl)

    return {
        "currency": currency,
        "watchlists": enriched_wls,
        "triggered_alerts": triggered_list,
        "summary": {
            "watchlist_count": len(enriched_wls),
            "total_stocks": len(items),
            "total_alerts": total_alerts,
            "triggered_count": total_triggered,
        },
    }


def create_watchlist(db_path: Path, name: str, description: str = "", color: str = "#10b981") -> dict[str, Any]:
    clean = name.strip()
    if not clean:
        raise ValueError("Watchlist name cannot be empty")
    now = utc_now_iso()
    wid = uuid7()
    with get_conn(db_path) as conn:
        dup = conn.execute(
            "SELECT id FROM stock_watchlists WHERE LOWER(name) = LOWER(?) AND deleted_at IS NULL",
            (clean,),
        ).fetchone()
        if dup:
            raise ValueError(f"Watchlist '{clean}' already exists")
        conn.execute(
            """
            INSERT INTO stock_watchlists (id, name, description, color, created_at, updated_at, deleted_at)
            VALUES (?, ?, ?, ?, ?, ?, NULL)
            """,
            (wid, clean, description.strip(), color.strip() or "#10b981", now, now),
        )
        row = dict(conn.execute("SELECT * FROM stock_watchlists WHERE id = ?", (wid,)).fetchone())
    row["stocks"] = []
    row["stock_count"] = 0
    row["triggered_count"] = 0
    return row


def delete_watchlist(db_path: Path, watchlist_id: str) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        active_count = int(
            conn.execute("SELECT COUNT(*) FROM stock_watchlists WHERE deleted_at IS NULL").fetchone()[0]
        )
        if active_count <= 1:
            raise ValueError("At least one watchlist must remain active")
        cur = conn.execute(
            "UPDATE stock_watchlists SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (now, now, watchlist_id),
        )
        if cur.rowcount > 0:
            conn.execute(
                "UPDATE stock_watchlist_items SET deleted_at = ?, updated_at = ? WHERE watchlist_id = ? AND deleted_at IS NULL",
                (now, now, watchlist_id),
            )
            return True
        return False


def add_stock_to_watchlist(db_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    symbol = data["symbol"].strip().upper()
    if not symbol:
        raise ValueError("Ticker symbol is required")
    clean_tags = sorted({t.strip().lower() for t in (data.get("tags") or []) if t.strip()})
    cur_price = float(data["current_price"]) if data.get("current_price") is not None else None

    with get_conn(db_path) as conn:
        wl_id = data.get("watchlist_id") or _ensure_default_watchlist(conn)
        wl_ok = conn.execute(
            "SELECT id FROM stock_watchlists WHERE id = ? AND deleted_at IS NULL",
            (wl_id,),
        ).fetchone()
        if not wl_ok:
            raise KeyError("Watchlist not found")

        existing = conn.execute(
            """
            SELECT * FROM stock_watchlist_items
            WHERE watchlist_id = ? AND symbol = ? AND deleted_at IS NULL
            """,
            (wl_id, symbol),
        ).fetchone()

        if existing:
            sid = existing["id"]
            if cur_price is not None:
                conn.execute(
                    "UPDATE stock_watchlist_items SET current_price = ?, last_price_at = ?, updated_at = ? WHERE id = ?",
                    (cur_price, now, now, sid),
                )
            item_row = dict(conn.execute("SELECT * FROM stock_watchlist_items WHERE id = ?", (sid,)).fetchone())
        else:
            sid = uuid7()
            conn.execute(
                """
                INSERT INTO stock_watchlist_items (
                    id, watchlist_id, symbol, company_name, current_price, last_price_at,
                    target_buy_price, notes, tags_json, created_at, updated_at, deleted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    sid,
                    wl_id,
                    symbol,
                    (data.get("company_name") or symbol).strip(),
                    cur_price,
                    now if cur_price is not None else None,
                    float(data["alert_price"]) if data.get("alert_price") is not None else None,
                    (data.get("notes") or "").strip(),
                    json.dumps(clean_tags),
                    now,
                    now,
                ),
            )
            item_row = dict(conn.execute("SELECT * FROM stock_watchlist_items WHERE id = ?", (sid,)).fetchone())

        if data.get("alert_price") is not None:
            cond = data.get("alert_condition") or "below"
            ap = float(data["alert_price"])
            trig_ts = now if (cur_price is not None and ((cond == "below" and cur_price <= ap) or (cond == "above" and cur_price >= ap))) else None
            conn.execute(
                """
                INSERT INTO stock_alerts (
                    id, stock_item_id, condition, target_price, label,
                    is_active, triggered_at, created_at, updated_at, deleted_at
                ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, NULL)
                """,
                (
                    uuid7(),
                    sid,
                    cond,
                    ap,
                    (data.get("alert_label") or ("Buy Dip" if cond == "below" else "Breakout")).strip(),
                    trig_ts,
                    now,
                    now,
                ),
            )

        item_alerts = [
            _evaluate_alert(dict(a), float(item_row["current_price"]) if item_row["current_price"] is not None else None)
            for a in conn.execute(
                "SELECT * FROM stock_alerts WHERE stock_item_id = ? AND deleted_at IS NULL ORDER BY target_price ASC",
                (sid,),
            ).fetchall()
        ]

    item_row["tags"] = json.loads(item_row.pop("tags_json") or "[]")
    item_row["alerts"] = item_alerts
    item_row["triggered_count"] = sum(1 for a in item_alerts if a["triggered"])
    return item_row


def update_stock_price(db_path: Path, stock_item_id: str, current_price: float) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM stock_watchlist_items WHERE id = ? AND deleted_at IS NULL",
            (stock_item_id,),
        ).fetchone()
        if not row:
            raise KeyError("Stock not found in watchlist")
        conn.execute(
            "UPDATE stock_watchlist_items SET current_price = ?, last_price_at = ?, updated_at = ? WHERE id = ?",
            (float(current_price), now, now, stock_item_id),
        )
        _sync_item_alert_triggers(conn, stock_item_id, float(current_price), now)
        updated = dict(conn.execute("SELECT * FROM stock_watchlist_items WHERE id = ?", (stock_item_id,)).fetchone())
        item_alerts = [
            _evaluate_alert(dict(a), float(current_price))
            for a in conn.execute(
                "SELECT * FROM stock_alerts WHERE stock_item_id = ? AND deleted_at IS NULL ORDER BY target_price ASC",
                (stock_item_id,),
            ).fetchall()
        ]
    updated["tags"] = json.loads(updated.pop("tags_json") or "[]")
    updated["alerts"] = item_alerts
    updated["triggered_count"] = sum(1 for a in item_alerts if a["triggered"])
    return updated


def delete_stock_from_watchlist(db_path: Path, stock_item_id: str) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE stock_watchlist_items SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (now, now, stock_item_id),
        )
        if cur.rowcount > 0:
            conn.execute(
                "UPDATE stock_alerts SET deleted_at = ?, updated_at = ? WHERE stock_item_id = ? AND deleted_at IS NULL",
                (now, now, stock_item_id),
            )
            return True
        return False


def create_stock_alert(
    db_path: Path,
    stock_item_id: str,
    condition: str,
    target_price: float,
    label: str = "",
) -> dict[str, Any]:
    now = utc_now_iso()
    aid = uuid7()
    with get_conn(db_path) as conn:
        item = conn.execute(
            "SELECT id, current_price FROM stock_watchlist_items WHERE id = ? AND deleted_at IS NULL",
            (stock_item_id,),
        ).fetchone()
        if not item:
            raise KeyError("Watchlist stock not found")
        cur_p = float(item["current_price"]) if item["current_price"] is not None else None
        trig = now if (cur_p is not None and ((condition == "below" and cur_p <= target_price) or (condition == "above" and cur_p >= target_price))) else None
        conn.execute(
            """
            INSERT INTO stock_alerts (
                id, stock_item_id, condition, target_price, label,
                is_active, triggered_at, created_at, updated_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, NULL)
            """,
            (aid, stock_item_id, condition, float(target_price), label.strip() or ("Buy Dip" if condition == "below" else "Breakout"), trig, now, now),
        )
        row = dict(conn.execute("SELECT * FROM stock_alerts WHERE id = ?", (aid,)).fetchone())
    return _evaluate_alert(row, cur_p)


def toggle_stock_alert(db_path: Path, alert_id: str, is_active: bool) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM stock_alerts WHERE id = ? AND deleted_at IS NULL", (alert_id,)).fetchone()
        if not row:
            raise KeyError("Alert not found")
        conn.execute(
            "UPDATE stock_alerts SET is_active = ?, updated_at = ? WHERE id = ?",
            (1 if is_active else 0, now, alert_id),
        )
        parent = conn.execute(
            "SELECT current_price FROM stock_watchlist_items WHERE id = ?",
            (row["stock_item_id"],),
        ).fetchone()
        cur_p = float(parent["current_price"]) if (parent and parent["current_price"] is not None) else None
        updated = dict(conn.execute("SELECT * FROM stock_alerts WHERE id = ?", (alert_id,)).fetchone())
    return _evaluate_alert(updated, cur_p)


def delete_stock_alert(db_path: Path, alert_id: str) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE stock_alerts SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (now, now, alert_id),
        )
        return cur.rowcount > 0


def _sync_item_alert_triggers(conn: Any, stock_item_id: str, current_price: float, now: str) -> None:
    alerts = conn.execute(
        "SELECT id, condition, target_price, is_active, triggered_at FROM stock_alerts WHERE stock_item_id = ? AND deleted_at IS NULL",
        (stock_item_id,),
    ).fetchall()
    for a in alerts:
        if not a["is_active"]:
            continue
        tgt = float(a["target_price"])
        hit = current_price <= tgt if a["condition"] == "below" else current_price >= tgt
        if hit and not a["triggered_at"]:
            conn.execute("UPDATE stock_alerts SET triggered_at = ?, updated_at = ? WHERE id = ?", (now, now, a["id"]))
        elif not hit and a["triggered_at"]:
            conn.execute("UPDATE stock_alerts SET triggered_at = NULL, updated_at = ? WHERE id = ?", (now, a["id"]))


def refresh_all_watchlist_prices(db_path: Path) -> dict[str, Any]:
    """Fetch live quotes for every ticker in stock_watchlist_items and evaluate alerts."""
    now = utc_now_iso()
    updated: list[str] = []
    skipped: list[str] = []
    cache: dict[str, float | None] = {}

    with get_conn(db_path) as conn:
        prof = conn.execute("SELECT tax_country, currency FROM user_profile WHERE id = 'default'").fetchone()
        country = (prof["tax_country"] if prof else "IN") or "IN"
        ccy = (prof["currency"] if prof else "INR") or "INR"
        rows = conn.execute(
            "SELECT id, symbol FROM stock_watchlist_items WHERE deleted_at IS NULL"
        ).fetchall()
        for r in rows:
            sym = r["symbol"]
            if sym not in cache:
                cache[sym] = MarketPriceProvider.fetch_price(
                    sym, currency=ccy, tax_category="equity", country_code=country
                )
            price = cache[sym]
            if price is not None:
                conn.execute(
                    "UPDATE stock_watchlist_items SET current_price = ?, last_price_at = ?, updated_at = ? WHERE id = ?",
                    (price, now, now, r["id"]),
                )
                _sync_item_alert_triggers(conn, r["id"], float(price), now)
                if sym not in updated:
                    updated.append(sym)
            elif sym not in skipped:
                skipped.append(sym)

    return {"updated": updated, "skipped": skipped}
