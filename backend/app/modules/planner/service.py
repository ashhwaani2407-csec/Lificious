"""Planner service logic: tasks, scheduled events, and recurrence expansion."""

from __future__ import annotations

import calendar
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from app.core.snapshots import refresh_snapshot
from app.database import get_conn, local_today_iso, utc_now_iso, uuid7


def _add_months(src_date: date, months: int) -> date:
    month_idx = src_date.month - 1 + months
    year = src_date.year + month_idx // 12
    month = month_idx % 12 + 1
    day = min(src_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _next_occurrence_date(base_date_str: str | None, rule: str) -> str:
    base = date.fromisoformat(base_date_str) if base_date_str else date.today()
    rule_norm = rule.lower().strip()
    if rule_norm == "daily":
        return (base + timedelta(days=1)).isoformat()
    if rule_norm == "weekly":
        return (base + timedelta(days=7)).isoformat()
    if rule_norm == "monthly":
        return _add_months(base, 1).isoformat()
    raise ValueError(f"Unsupported recurrence_rule: {rule}")


def _shift_iso_datetime(iso_dt: str | None, old_base: str | None, new_base: str) -> str | None:
    if not iso_dt:
        return None
    old_date = date.fromisoformat(old_base) if old_base else date.fromisoformat(iso_dt[:10])
    delta = date.fromisoformat(new_base) - old_date
    dt = datetime.fromisoformat(iso_dt)
    return (dt + delta).isoformat()


def _serialize_task(row: Any) -> dict[str, Any]:
    d = dict(row)
    d["tags"] = json.loads(d.pop("tags_json") or "[]")
    d["is_event"] = bool(d["is_event"])
    d["billable"] = bool(d["billable"])
    return d


def list_planner_items(
    db_path: Path,
    start_date: str | None = None,
    end_date: str | None = None,
    status: str | None = None,
    unscheduled: bool | None = None,
) -> list[dict[str, Any]]:
    """Query active tasks and calendar events with optional date/status filters."""
    clauses = ["deleted_at IS NULL"]
    params: list[Any] = []

    if status:
        clauses.append("status = ?")
        params.append(status)
    if unscheduled is True:
        clauses.append("due_date IS NULL AND start_at IS NULL")
    if start_date and end_date:
        clauses.append(
            "((due_date BETWEEN ? AND ?) OR (substr(COALESCE(start_at, ''), 1, 10) BETWEEN ? AND ?))"
        )
        params.extend([start_date, end_date, start_date, end_date])
    elif start_date:
        clauses.append("(due_date >= ? OR substr(COALESCE(start_at, ''), 1, 10) >= ?)")
        params.extend([start_date, start_date])

    where = " AND ".join(clauses)
    with get_conn(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM tasks
            WHERE {where}
            ORDER BY COALESCE(start_at, due_date, '9999-12-31') ASC,
                     CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END ASC,
                     created_at DESC
            """,
            params,
        ).fetchall()
    return [_serialize_task(r) for r in rows]


def create_planner_item(db_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    """Create a task or calendar event and refresh its day's snapshot."""
    now = utc_now_iso()
    item_id = uuid7()
    due_date = data.get("due_date")
    start_at = data.get("start_at")
    if not due_date and start_at:
        due_date = start_at[:10]

    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO tasks (
                id, title, notes, status, priority, due_date, start_at, end_at,
                is_event, recurrence_rule, tags_json, billable, completed_at,
                created_at, updated_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, NULL)
            """,
            (
                item_id,
                data["title"].strip(),
                data.get("notes", ""),
                data.get("status", "pending"),
                data.get("priority", "medium"),
                due_date,
                start_at,
                data.get("end_at"),
                1 if data.get("is_event") else 0,
                data.get("recurrence_rule"),
                json.dumps(data.get("tags") or []),
                1 if data.get("billable") else 0,
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (item_id,)).fetchone()
        created = _serialize_task(row)

    if due_date:
        refresh_snapshot(db_path, due_date)
    return created


def update_planner_item(db_path: Path, item_id: str, updates: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Update a planner item; auto-spawns next occurrence when a recurring item is completed."""
    now = utc_now_iso()
    spawned: dict[str, Any] | None = None

    with get_conn(db_path) as conn:
        existing_row = conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND deleted_at IS NULL",
            (item_id,),
        ).fetchone()
        if not existing_row:
            raise KeyError("Planner item not found")
        existing = dict(existing_row)

        fields = dict(updates)
        if "tags" in fields:
            fields["tags_json"] = json.dumps(fields.pop("tags") or [])
        if "is_event" in fields:
            fields["is_event"] = 1 if fields["is_event"] else 0
        if "billable" in fields:
            fields["billable"] = 1 if fields["billable"] else 0

        new_status = fields.get("status", existing["status"])
        transitioned_to_done = existing["status"] != "done" and new_status == "done"
        if transitioned_to_done:
            fields["completed_at"] = now
        elif "status" in fields and new_status != "done":
            fields["completed_at"] = None

        fields["updated_at"] = now
        set_clause = ", ".join(f"{k} = ?" for k in fields)
        conn.execute(
            f"UPDATE tasks SET {set_clause} WHERE id = ?",
            [*fields.values(), item_id],
        )
        updated_row = conn.execute("SELECT * FROM tasks WHERE id = ?", (item_id,)).fetchone()
        updated = _serialize_task(updated_row)

        recurrence = updated.get("recurrence_rule")
        if transitioned_to_done and recurrence:
            next_due = _next_occurrence_date(updated.get("due_date"), recurrence)
            next_start = _shift_iso_datetime(updated.get("start_at"), updated.get("due_date"), next_due)
            next_end = _shift_iso_datetime(updated.get("end_at"), updated.get("due_date"), next_due)
            next_id = uuid7()
            conn.execute(
                """
                INSERT INTO tasks (
                    id, title, notes, status, priority, due_date, start_at, end_at,
                    is_event, recurrence_rule, tags_json, billable, completed_at,
                    created_at, updated_at, deleted_at
                ) VALUES (?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, NULL)
                """,
                (
                    next_id,
                    updated["title"],
                    updated["notes"],
                    updated["priority"],
                    next_due,
                    next_start,
                    next_end,
                    1 if updated["is_event"] else 0,
                    recurrence,
                    json.dumps(updated["tags"]),
                    1 if updated["billable"] else 0,
                    now,
                    now,
                ),
            )
            spawn_row = conn.execute("SELECT * FROM tasks WHERE id = ?", (next_id,)).fetchone()
            spawned = _serialize_task(spawn_row)

    dates_to_refresh = {d for d in [existing.get("due_date"), updated.get("due_date"), spawned.get("due_date") if spawned else None] if d}
    for d in dates_to_refresh:
        refresh_snapshot(db_path, d)
    return updated, spawned


def delete_planner_item(db_path: Path, item_id: str) -> bool:
    """Soft-delete a planner item and refresh its snapshot date."""
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT due_date FROM tasks WHERE id = ? AND deleted_at IS NULL", (item_id,)).fetchone()
        if not row:
            return False
        conn.execute(
            "UPDATE tasks SET deleted_at = ?, updated_at = ? WHERE id = ?",
            (now, now, item_id),
        )
        due_date = row["due_date"]
    if due_date:
        refresh_snapshot(db_path, due_date)
    return True


def get_today_planner_summary(db_path: Path, target_date: str | None = None) -> dict[str, Any]:
    """Return due today, overdue pending items, scheduled events, and unscheduled backlog."""
    today = target_date or local_today_iso()
    with get_conn(db_path) as conn:
        today_rows = conn.execute(
            """
            SELECT * FROM tasks
            WHERE deleted_at IS NULL
              AND (due_date = ? OR substr(COALESCE(start_at, ''), 1, 10) = ?)
            ORDER BY COALESCE(start_at, '9999-12-31') ASC,
                     CASE status WHEN 'pending' THEN 0 WHEN 'snoozed' THEN 1 ELSE 2 END ASC,
                     CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END ASC
            """,
            (today, today),
        ).fetchall()
        overdue_rows = conn.execute(
            """
            SELECT * FROM tasks
            WHERE deleted_at IS NULL AND status = 'pending' AND due_date IS NOT NULL AND due_date < ?
            ORDER BY due_date ASC
            """,
            (today,),
        ).fetchall()
        backlog_rows = conn.execute(
            """
            SELECT * FROM tasks
            WHERE deleted_at IS NULL AND status != 'done' AND due_date IS NULL AND start_at IS NULL
            ORDER BY CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END ASC, created_at DESC
            """,
        ).fetchall()

    today_items = [_serialize_task(r) for r in today_rows]
    return {
        "date": today,
        "tasks_today": [i for i in today_items if not i["is_event"]],
        "events_today": [i for i in today_items if i["is_event"]],
        "overdue": [_serialize_task(r) for r in overdue_rows],
        "backlog": [_serialize_task(r) for r in backlog_rows],
    }
