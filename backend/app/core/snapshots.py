"""DailySnapshot materialization and Rolling Consistency % engine."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.database import get_conn, local_today_iso, utc_now_iso, uuid7
from app.modules.fitness.calculator import compute_nutrition_targets
from app.modules.investments.tax_engine import compute_portfolio_and_taxes


def _compute_portfolio_value(conn: Any) -> float:
    """Compute current holdings market value matching FIFO/live/manual/FD valuations."""
    assets = [dict(r) for r in conn.execute("SELECT * FROM assets WHERE deleted_at IS NULL").fetchall()]
    txs = [dict(r) for r in conn.execute("SELECT * FROM investment_transactions WHERE deleted_at IS NULL").fetchall()]
    if not assets or not txs:
        return 0.0
    rep = compute_portfolio_and_taxes(assets, txs, {"fiscal_year_start_month": 4, "categories": {}}, date.today().year)
    return float(rep["portfolio"]["total_market_value"])


def refresh_snapshot(db_path: Path, snapshot_date: str | None = None) -> dict[str, Any]:
    """Recompute and upsert the unified daily_snapshots row for snapshot_date."""
    target_date = snapshot_date or local_today_iso()
    now = utc_now_iso()

    with get_conn(db_path) as conn:
        profile_row = conn.execute("SELECT * FROM user_profile WHERE id = 'default'").fetchone()
        profile = dict(profile_row) if profile_row else {}
        targets = json.loads(profile.get("consistency_targets_json") or "{}")
        cal_tol_pct = float(targets.get("calorie_tolerance_pct", 15))
        min_task_pct = float(targets.get("min_task_pct", 70))

        nutrition = compute_nutrition_targets(profile)
        cal_required = float(nutrition["required_calories"])

        # Planner counts for target_date
        task_row = conn.execute(
            """
            SELECT
                SUM(CASE WHEN is_event = 0 THEN 1 ELSE 0 END) AS tasks_due,
                SUM(CASE WHEN is_event = 0 AND status = 'done' THEN 1 ELSE 0 END) AS tasks_done,
                SUM(CASE WHEN is_event = 1 THEN 1 ELSE 0 END) AS events_count
            FROM tasks
            WHERE deleted_at IS NULL
              AND (due_date = ? OR substr(COALESCE(start_at, ''), 1, 10) = ?)
            """,
            (target_date, target_date),
        ).fetchone()
        tasks_due = int(task_row["tasks_due"] or 0)
        tasks_done = int(task_row["tasks_done"] or 0)
        events_count = int(task_row["events_count"] or 0)

        # Fitness sums for target_date
        fit_row = conn.execute(
            """
            SELECT
                SUM(CASE WHEN log_type = 'intake' THEN calories ELSE 0 END) AS cal_in,
                SUM(CASE WHEN log_type = 'workout' THEN calories ELSE 0 END) AS cal_burned
            FROM fitness_logs
            WHERE deleted_at IS NULL AND log_date = ?
            """,
            (target_date,),
        ).fetchone()
        cal_in = round(float(fit_row["cal_in"] or 0.0), 1)
        cal_burned = round(float(fit_row["cal_burned"] or 0.0), 1)
        net_cal = round(cal_in - cal_burned, 1)

        fitness_on_target = 0
        if cal_in > 0 and cal_required > 0:
            allowed_diff = cal_required * (cal_tol_pct / 100.0)
            if abs(net_cal - cal_required) <= allowed_diff:
                fitness_on_target = 1

        planner_on_target = 0
        if tasks_due > 0 and (tasks_done / tasks_due * 100.0) >= min_task_pct:
            planner_on_target = 1

        # Weird section counts & unique tags
        weird_rows = conn.execute(
            """
            SELECT tags_json FROM weird_entries
            WHERE deleted_at IS NULL AND entry_date = ?
            """,
            (target_date,),
        ).fetchall()
        weird_count = len(weird_rows)
        tags_set: set[str] = set()
        for wr in weird_rows:
            for t in json.loads(wr["tags_json"] or "[]"):
                if isinstance(t, str) and t.strip():
                    tags_set.add(t.strip().lower())

        portfolio_value = _compute_portfolio_value(conn)

        exp_row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0.0) AS spent FROM expenses WHERE deleted_at IS NULL AND spend_date = ?",
            (target_date,),
        ).fetchone()
        expenses_today = round(float(exp_row["spent"] or 0.0), 2)

        loan_row = conn.execute(
            "SELECT COALESCE(SUM(outstanding_amount), 0.0) AS loans FROM loans WHERE deleted_at IS NULL"
        ).fetchone()
        total_loans = round(float(loan_row["loans"] or 0.0), 2)
        cash_balance = round(float(profile.get("cash_balance") or 0.0), 2)
        net_worth = round(portfolio_value + cash_balance - total_loans, 2)

        existing = conn.execute(
            "SELECT id FROM daily_snapshots WHERE snapshot_date = ?",
            (target_date,),
        ).fetchone()
        snap_id = existing["id"] if existing else uuid7()

        conn.execute(
            """
            INSERT INTO daily_snapshots (
                id, snapshot_date, tasks_due, tasks_done, events_count,
                calories_required, calories_in, calories_burned, net_calories,
                fitness_on_target, planner_on_target, weird_count, weird_tags_json,
                portfolio_value, expenses_today, net_worth, created_at, updated_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            ON CONFLICT(snapshot_date) DO UPDATE SET
                tasks_due = excluded.tasks_due,
                tasks_done = excluded.tasks_done,
                events_count = excluded.events_count,
                calories_required = excluded.calories_required,
                calories_in = excluded.calories_in,
                calories_burned = excluded.calories_burned,
                net_calories = excluded.net_calories,
                fitness_on_target = excluded.fitness_on_target,
                planner_on_target = excluded.planner_on_target,
                weird_count = excluded.weird_count,
                weird_tags_json = excluded.weird_tags_json,
                portfolio_value = excluded.portfolio_value,
                expenses_today = excluded.expenses_today,
                net_worth = excluded.net_worth,
                updated_at = excluded.updated_at,
                deleted_at = NULL
            """,
            (
                snap_id,
                target_date,
                tasks_due,
                tasks_done,
                events_count,
                cal_required,
                cal_in,
                cal_burned,
                net_cal,
                fitness_on_target,
                planner_on_target,
                weird_count,
                json.dumps(sorted(tags_set)),
                portfolio_value,
                expenses_today,
                net_worth,
                now,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM daily_snapshots WHERE snapshot_date = ?",
            (target_date,),
        ).fetchone()
        result = dict(row)
        result["weird_tags"] = json.loads(result.pop("weird_tags_json") or "[]")
        return result


def get_rolling_consistency(db_path: Path, days: int = 30, end_date: str | None = None) -> dict[str, Any]:
    """Compute non-fragile rolling consistency percentages across Planner and Fitness."""
    end_dt = date.fromisoformat(end_date or local_today_iso())
    start_dt = end_dt - timedelta(days=days - 1)
    start_iso, end_iso = start_dt.isoformat(), end_dt.isoformat()

    # Ensure today's snapshot exists and is fresh
    refresh_snapshot(db_path, end_iso)

    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM daily_snapshots
            WHERE deleted_at IS NULL AND snapshot_date BETWEEN ? AND ?
            ORDER BY snapshot_date ASC
            """,
            (start_iso, end_iso),
        ).fetchall()

    by_date = {r["snapshot_date"]: dict(r) for r in rows}

    fitness_logged_days = 0
    fitness_hit_days = 0
    planner_active_days = 0
    planner_hit_days = 0
    combined_active_days = 0
    combined_score_sum = 0.0
    daily_series: list[dict[str, Any]] = []

    for offset in range(days):
        d = (start_dt + timedelta(days=offset)).isoformat()
        snap = by_date.get(d)
        if not snap:
            daily_series.append({"date": d, "score": None, "fitness_hit": None, "planner_hit": None})
            continue

        has_fit = float(snap["calories_in"]) > 0
        has_plan = int(snap["tasks_due"]) > 0
        fit_hit = bool(snap["fitness_on_target"]) if has_fit else None
        plan_hit = bool(snap["planner_on_target"]) if has_plan else None

        if has_fit:
            fitness_logged_days += 1
            fitness_hit_days += int(snap["fitness_on_target"])
        if has_plan:
            planner_active_days += 1
            planner_hit_days += int(snap["planner_on_target"])

        day_parts: list[float] = []
        if fit_hit is not None:
            day_parts.append(1.0 if fit_hit else 0.0)
        if plan_hit is not None:
            day_parts.append(1.0 if plan_hit else 0.0)

        day_score = round((sum(day_parts) / len(day_parts)) * 100.0, 1) if day_parts else None
        if day_score is not None:
            combined_active_days += 1
            combined_score_sum += day_score

        daily_series.append({
            "date": d,
            "score": day_score,
            "fitness_hit": fit_hit,
            "planner_hit": plan_hit,
            "weird_count": int(snap["weird_count"]),
        })

    fitness_pct = round((fitness_hit_days / fitness_logged_days) * 100.0, 1) if fitness_logged_days else 0.0
    planner_pct = round((planner_hit_days / planner_active_days) * 100.0, 1) if planner_active_days else 0.0
    overall_pct = round(combined_score_sum / combined_active_days, 1) if combined_active_days else 0.0

    return {
        "window_days": days,
        "start_date": start_iso,
        "end_date": end_iso,
        "overall_consistency_pct": overall_pct,
        "active_days": combined_active_days,
        "fitness_consistency_pct": fitness_pct,
        "fitness_hit_days": fitness_hit_days,
        "fitness_logged_days": fitness_logged_days,
        "planner_consistency_pct": planner_pct,
        "planner_hit_days": planner_hit_days,
        "planner_active_days": planner_active_days,
        "daily_series": daily_series,
    }
