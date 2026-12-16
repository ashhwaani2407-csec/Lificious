"""Built-in regional holiday presets and custom user holiday storage."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.database import get_conn, utc_now_iso, uuid7

# Built-in holiday catalog by country code (2025-2027) for color-coded calendar highlights.
BUILTIN_HOLIDAYS: dict[str, list[dict[str, str]]] = {
    "IN": [
        # 2025
        {"holiday_date": "2025-01-01", "name": "New Year's Day", "holiday_type": "observance"},
        {"holiday_date": "2025-01-26", "name": "Republic Day", "holiday_type": "national"},
        {"holiday_date": "2025-03-14", "name": "Holi", "holiday_type": "festival"},
        {"holiday_date": "2025-08-15", "name": "Independence Day", "holiday_type": "national"},
        {"holiday_date": "2025-10-02", "name": "Gandhi Jayanti", "holiday_type": "national"},
        {"holiday_date": "2025-10-20", "name": "Diwali", "holiday_type": "festival"},
        {"holiday_date": "2025-12-25", "name": "Christmas Day", "holiday_type": "national"},
        # 2026
        {"holiday_date": "2026-01-01", "name": "New Year's Day", "holiday_type": "observance"},
        {"holiday_date": "2026-01-14", "name": "Makar Sankranti / Pongal", "holiday_type": "festival"},
        {"holiday_date": "2026-01-26", "name": "Republic Day", "holiday_type": "national"},
        {"holiday_date": "2026-03-04", "name": "Holi", "holiday_type": "festival"},
        {"holiday_date": "2026-03-21", "name": "Eid ul-Fitr", "holiday_type": "festival"},
        {"holiday_date": "2026-04-03", "name": "Good Friday", "holiday_type": "observance"},
        {"holiday_date": "2026-05-01", "name": "Labour Day", "holiday_type": "observance"},
        {"holiday_date": "2026-08-15", "name": "Independence Day", "holiday_type": "national"},
        {"holiday_date": "2026-10-02", "name": "Gandhi Jayanti", "holiday_type": "national"},
        {"holiday_date": "2026-10-20", "name": "Dussehra", "holiday_type": "festival"},
        {"holiday_date": "2026-11-08", "name": "Diwali", "holiday_type": "festival"},
        {"holiday_date": "2026-11-24", "name": "Guru Nanak Jayanti", "holiday_type": "festival"},
        {"holiday_date": "2026-12-24", "name": "Christmas Eve", "holiday_type": "observance"},
        {"holiday_date": "2026-12-25", "name": "Christmas Day", "holiday_type": "national"},
        {"holiday_date": "2026-12-31", "name": "New Year's Eve", "holiday_type": "observance"},
        # 2027
        {"holiday_date": "2027-01-01", "name": "New Year's Day", "holiday_type": "observance"},
        {"holiday_date": "2027-01-26", "name": "Republic Day", "holiday_type": "national"},
        {"holiday_date": "2027-03-22", "name": "Holi", "holiday_type": "festival"},
        {"holiday_date": "2027-08-15", "name": "Independence Day", "holiday_type": "national"},
        {"holiday_date": "2027-10-02", "name": "Gandhi Jayanti", "holiday_type": "national"},
        {"holiday_date": "2027-10-29", "name": "Diwali", "holiday_type": "festival"},
        {"holiday_date": "2027-12-25", "name": "Christmas Day", "holiday_type": "national"},
    ],
    "US": [
        # 2025
        {"holiday_date": "2025-01-01", "name": "New Year's Day", "holiday_type": "national"},
        {"holiday_date": "2025-07-04", "name": "Independence Day", "holiday_type": "national"},
        {"holiday_date": "2025-11-27", "name": "Thanksgiving Day", "holiday_type": "festival"},
        {"holiday_date": "2025-12-25", "name": "Christmas Day", "holiday_type": "national"},
        # 2026
        {"holiday_date": "2026-01-01", "name": "New Year's Day", "holiday_type": "national"},
        {"holiday_date": "2026-01-19", "name": "MLK Jr. Day", "holiday_type": "national"},
        {"holiday_date": "2026-02-16", "name": "Presidents' Day", "holiday_type": "observance"},
        {"holiday_date": "2026-05-25", "name": "Memorial Day", "holiday_type": "national"},
        {"holiday_date": "2026-06-19", "name": "Juneteenth", "holiday_type": "national"},
        {"holiday_date": "2026-07-04", "name": "Independence Day", "holiday_type": "national"},
        {"holiday_date": "2026-09-07", "name": "Labor Day", "holiday_type": "national"},
        {"holiday_date": "2026-10-31", "name": "Halloween", "holiday_type": "festival"},
        {"holiday_date": "2026-11-11", "name": "Veterans Day", "holiday_type": "national"},
        {"holiday_date": "2026-11-26", "name": "Thanksgiving Day", "holiday_type": "festival"},
        {"holiday_date": "2026-12-24", "name": "Christmas Eve", "holiday_type": "observance"},
        {"holiday_date": "2026-12-25", "name": "Christmas Day", "holiday_type": "national"},
        {"holiday_date": "2026-12-31", "name": "New Year's Eve", "holiday_type": "observance"},
        # 2027
        {"holiday_date": "2027-01-01", "name": "New Year's Day", "holiday_type": "national"},
        {"holiday_date": "2027-07-04", "name": "Independence Day", "holiday_type": "national"},
        {"holiday_date": "2027-11-25", "name": "Thanksgiving Day", "holiday_type": "festival"},
        {"holiday_date": "2027-12-25", "name": "Christmas Day", "holiday_type": "national"},
    ],
}


def list_holidays(
    db_path: Path,
    start_date: str | None = None,
    end_date: str | None = None,
    country_code: str | None = None,
) -> list[dict[str, Any]]:
    """Return built-in regional holidays merged with custom user holidays."""
    with get_conn(db_path) as conn:
        if not country_code:
            prof = conn.execute("SELECT tax_country FROM user_profile WHERE id = 'default'").fetchone()
            country_code = prof["tax_country"] if prof else "IN"

        clauses = ["deleted_at IS NULL"]
        params: list[Any] = []
        if start_date and end_date:
            clauses.append("holiday_date BETWEEN ? AND ?")
            params.extend([start_date, end_date])
        elif start_date:
            clauses.append("holiday_date >= ?")
            params.append(start_date)

        rows = conn.execute(
            f"SELECT * FROM holidays WHERE {' AND '.join(clauses)} ORDER BY holiday_date ASC",
            params,
        ).fetchall()

    results: list[dict[str, Any]] = []
    for item in BUILTIN_HOLIDAYS.get(country_code.upper(), BUILTIN_HOLIDAYS["IN"]):
        d = item["holiday_date"]
        if start_date and d < start_date:
            continue
        if end_date and d > end_date:
            continue
        results.append({
            "id": f"builtin-{country_code.upper()}-{d}-{item['name'].lower().replace(' ', '-')}",
            "holiday_date": d,
            "name": item["name"],
            "holiday_type": item["holiday_type"],
            "notes": f"{country_code.upper()} preset",
            "source": "builtin",
        })

    for r in rows:
        results.append({
            "id": r["id"],
            "holiday_date": r["holiday_date"],
            "name": r["name"],
            "holiday_type": r["holiday_type"],
            "notes": r["notes"],
            "source": "custom",
        })

    results.sort(key=lambda x: (x["holiday_date"], x["source"], x["name"]))
    return results


def create_holiday(db_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    """Store a custom personal/regional holiday."""
    now = utc_now_iso()
    hid = uuid7()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO holidays (id, holiday_date, name, holiday_type, notes, created_at, updated_at, deleted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                hid,
                data["holiday_date"],
                data["name"].strip(),
                data.get("holiday_type", "personal"),
                data.get("notes", ""),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM holidays WHERE id = ?", (hid,)).fetchone()
    d = dict(row)
    d["source"] = "custom"
    return d


def delete_holiday(db_path: Path, holiday_id: str) -> bool:
    """Soft-delete a custom holiday."""
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE holidays SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (now, now, holiday_id),
        )
        return cur.rowcount > 0
