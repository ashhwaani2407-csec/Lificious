"""Investments service: assets, transaction ledger, live prices, and tax computation."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from app.core.snapshots import refresh_snapshot
from app.database import get_conn, local_today_iso, utc_now_iso, uuid7
from app.modules.investments.price_provider import MarketPriceProvider
from app.modules.investments.tax_engine import compute_portfolio_and_taxes, default_fiscal_year_for_date


def _load_assets_and_tx(conn: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    assets = [
        dict(r)
        for r in conn.execute("SELECT * FROM assets WHERE deleted_at IS NULL ORDER BY symbol ASC").fetchall()
    ]
    txs = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM investment_transactions WHERE deleted_at IS NULL ORDER BY tx_date DESC, created_at DESC"
        ).fetchall()
    ]
    return assets, txs


def upsert_asset(db_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    symbol = data["symbol"].strip().upper()
    with get_conn(db_path) as conn:
        existing = conn.execute("SELECT * FROM assets WHERE symbol = ?", (symbol,)).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE assets
                SET name = ?, tax_category = ?, currency = ?, manual_price = ?,
                    fd_interest_rate = ?, fd_tenure_months = ?, fd_compounding = ?,
                    deleted_at = NULL, updated_at = ?
                WHERE id = ?
                """,
                (
                    data.get("name") or existing["name"],
                    data.get("tax_category") or existing["tax_category"],
                    data.get("currency") or existing["currency"],
                    data.get("manual_price") if "manual_price" in data else existing["manual_price"],
                    data.get("fd_interest_rate") if "fd_interest_rate" in data else existing["fd_interest_rate"],
                    data.get("fd_tenure_months") if "fd_tenure_months" in data else existing["fd_tenure_months"],
                    data.get("fd_compounding") if "fd_compounding" in data else existing["fd_compounding"],
                    now,
                    existing["id"],
                ),
            )
            row = conn.execute("SELECT * FROM assets WHERE id = ?", (existing["id"],)).fetchone()
        else:
            aid = uuid7()
            conn.execute(
                """
                INSERT INTO assets (
                    id, symbol, name, tax_category, currency, manual_price,
                    fd_interest_rate, fd_tenure_months, fd_compounding,
                    created_at, updated_at, deleted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    aid,
                    symbol,
                    data.get("name") or symbol,
                    data.get("tax_category", "equity"),
                    data.get("currency", "INR"),
                    data.get("manual_price"),
                    data.get("fd_interest_rate"),
                    data.get("fd_tenure_months"),
                    data.get("fd_compounding"),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM assets WHERE id = ?", (aid,)).fetchone()
        result = dict(row)
    refresh_snapshot(db_path)
    return result


def update_asset(db_path: Path, asset_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    fields = dict(updates)
    fields["updated_at"] = now
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    with get_conn(db_path) as conn:
        cur = conn.execute(
            f"UPDATE assets SET {set_clause} WHERE id = ? AND deleted_at IS NULL",
            [*fields.values(), asset_id],
        )
        if cur.rowcount == 0:
            raise KeyError("Asset not found")
        row = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        res = dict(row)
    refresh_snapshot(db_path)
    return res


def record_transaction(db_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    tid = uuid7()
    tx_date = data.get("tx_date") or local_today_iso()

    with get_conn(db_path) as conn:
        asset = conn.execute(
            "SELECT id FROM assets WHERE id = ? AND deleted_at IS NULL",
            (data["asset_id"],),
        ).fetchone()
        if not asset:
            raise KeyError("Asset not found")

        conn.execute(
            """
            INSERT INTO investment_transactions (
                id, asset_id, tx_type, quantity, unit_price, fees, tds_withheld,
                tx_date, notes, created_at, updated_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                tid,
                data["asset_id"],
                data["tx_type"],
                float(data["quantity"]),
                float(data["unit_price"]),
                float(data.get("fees", 0.0)),
                float(data.get("tds_withheld", 0.0)),
                tx_date,
                data.get("notes", ""),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM investment_transactions WHERE id = ?", (tid,)).fetchone()
        created = dict(row)
    refresh_snapshot(db_path)
    return created


def quick_record_transaction(db_path: Path, parsed: dict[str, Any]) -> dict[str, Any]:
    """Ensure asset exists for quick-captured symbol and record transaction."""
    asset = upsert_asset(db_path, {"symbol": parsed["symbol"], "name": parsed["symbol"]})
    return record_transaction(
        db_path,
        {
            "asset_id": asset["id"],
            "tx_type": parsed["tx_type"],
            "quantity": parsed["quantity"],
            "unit_price": parsed["unit_price"],
            "fees": parsed.get("fees", 0.0),
            "tx_date": parsed.get("tx_date") or local_today_iso(),
            "notes": "Quick captured",
        },
    )


def list_transactions(db_path: Path) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT t.*, a.symbol, a.tax_category
            FROM investment_transactions t
            JOIN assets a ON a.id = t.asset_id
            WHERE t.deleted_at IS NULL AND a.deleted_at IS NULL
            ORDER BY t.tx_date DESC, t.created_at DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def delete_transaction(db_path: Path, tx_id: str) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE investment_transactions SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (now, now, tx_id),
        )
        ok = cur.rowcount > 0
    if ok:
        refresh_snapshot(db_path)
    return ok


def refresh_market_prices(db_path: Path) -> dict[str, Any]:
    now = utc_now_iso()
    updated: list[str] = []
    skipped: list[str] = []
    with get_conn(db_path) as conn:
        prof = conn.execute("SELECT tax_country, currency FROM user_profile WHERE id = 'default'").fetchone()
        country_code = (prof["tax_country"] if prof else "IN") or "IN"
        default_ccy = (prof["currency"] if prof else "INR") or "INR"
        assets = conn.execute(
            "SELECT id, symbol, tax_category, currency FROM assets WHERE deleted_at IS NULL"
        ).fetchall()
        for a in assets:
            price = MarketPriceProvider.fetch_price(
                a["symbol"],
                currency=a["currency"] or default_ccy,
                tax_category=a["tax_category"] or "equity",
                country_code=country_code,
            )
            if price is not None:
                conn.execute(
                    "UPDATE assets SET last_price = ?, last_price_at = ?, updated_at = ? WHERE id = ?",
                    (price, now, now, a["id"]),
                )
                updated.append(a["symbol"])
            else:
                skipped.append(a["symbol"])
    refresh_snapshot(db_path)
    return {"updated": updated, "skipped": skipped}


def get_tax_rules(db_path: Path) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM tax_rules WHERE deleted_at IS NULL ORDER BY country_code ASC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["rules"] = json.loads(d.pop("rules_json"))
        out.append(d)
    return out


def update_tax_rule(db_path: Path, country_code: str, rules: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    code = country_code.strip().upper()
    start_month = int(rules.get("fiscal_year_start_month", 4))
    with get_conn(db_path) as conn:
        existing = conn.execute("SELECT id FROM tax_rules WHERE country_code = ?", (code,)).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE tax_rules SET fiscal_year_start_month = ?, rules_json = ?, updated_at = ?, deleted_at = NULL
                WHERE country_code = ?
                """,
                (start_month, json.dumps(rules), now, code),
            )
        else:
            conn.execute(
                """
                INSERT INTO tax_rules (id, country_code, fiscal_year_start_month, rules_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (code, code, start_month, json.dumps(rules), now, now),
            )
        row = conn.execute("SELECT * FROM tax_rules WHERE country_code = ?", (code,)).fetchone()
    d = dict(row)
    d["rules"] = json.loads(d.pop("rules_json"))
    return d


def get_portfolio_and_tax_report(
    db_path: Path,
    fiscal_year: int | None = None,
    country_code: str | None = None,
) -> dict[str, Any]:
    with get_conn(db_path) as conn:
        profile = dict(conn.execute("SELECT * FROM user_profile WHERE id = 'default'").fetchone())
        code = (country_code or profile.get("tax_country") or "IN").upper()
        rule_row = conn.execute(
            "SELECT * FROM tax_rules WHERE country_code = ? AND deleted_at IS NULL",
            (code,),
        ).fetchone()
        if not rule_row:
            rule_row = conn.execute("SELECT * FROM tax_rules WHERE deleted_at IS NULL LIMIT 1").fetchone()
        rule_cfg = json.loads(rule_row["rules_json"]) if rule_row else {"fiscal_year_start_month": 4, "categories": {}, "dividend_rate": 0.30}
        assets, txs = _load_assets_and_tx(conn)

    fy = fiscal_year or default_fiscal_year_for_date(date.today(), int(rule_cfg.get("fiscal_year_start_month", 4)))
    report = compute_portfolio_and_taxes(assets, txs, rule_cfg, fy)
    report["country_code"] = code
    report["assets"] = assets
    return report
