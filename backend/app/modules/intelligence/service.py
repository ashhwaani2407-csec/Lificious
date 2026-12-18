"""Weekly Review digest generator and Cross-Module Correlation engine."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.core.snapshots import get_rolling_consistency, refresh_snapshot
from app.database import get_conn, local_today_iso, utc_now_iso, uuid7


def _refresh_window_snapshots(db_path: Path, start_dt: date, end_dt: date) -> None:
    """Ensure every snapshot in a short review window that has logs is up to date."""
    cur = start_dt
    while cur <= end_dt:
        refresh_snapshot(db_path, cur.isoformat())
        cur += timedelta(days=1)


def generate_weekly_review(db_path: Path, end_date: str | None = None) -> dict[str, Any]:
    """Compute and persist a 7-day Weekly Review digest ending at end_date."""
    end_dt = date.fromisoformat(end_date or local_today_iso())
    start_dt = end_dt - timedelta(days=6)
    start_iso, end_iso = start_dt.isoformat(), end_dt.isoformat()

    _refresh_window_snapshots(db_path, start_dt, end_dt)
    consistency = get_rolling_consistency(db_path, days=7, end_date=end_iso)

    with get_conn(db_path) as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM daily_snapshots
                WHERE deleted_at IS NULL AND snapshot_date BETWEEN ? AND ?
                ORDER BY snapshot_date ASC
                """,
                (start_iso, end_iso),
            ).fetchall()
        ]

        tasks_due = sum(int(r["tasks_due"]) for r in rows)
        tasks_done = sum(int(r["tasks_done"]) for r in rows)
        completion_pct = round((tasks_done / tasks_due * 100.0), 1) if tasks_due else 0.0

        fit_rows = [r for r in rows if float(r["calories_in"]) > 0]
        avg_cal_in = round(sum(float(r["calories_in"]) for r in fit_rows) / len(fit_rows), 1) if fit_rows else 0.0
        avg_cal_req = round(sum(float(r["calories_required"]) for r in rows) / len(rows), 1) if rows else 0.0
        cal_hit_days = sum(int(r["fitness_on_target"]) for r in fit_rows)

        weird_count = sum(int(r["weird_count"]) for r in rows)
        tag_counter: Counter[str] = Counter()
        for r in rows:
            for t in json.loads(r.get("weird_tags_json") or "[]"):
                tag_counter[t] += 1
        top_tags = [{"tag": tag, "count": cnt} for tag, cnt in tag_counter.most_common(5)]

        port_start = float(rows[0]["portfolio_value"]) if rows else 0.0
        port_end = float(rows[-1]["portfolio_value"]) if rows else 0.0
        port_delta = round(port_end - port_start, 2)

        highlights: list[str] = []
        highlights.append(f"7-day consistency score: {consistency['overall_consistency_pct']}%.")
        if tasks_due:
            highlights.append(f"Completed {tasks_done}/{tasks_due} planned tasks ({completion_pct}%).")
        if fit_rows:
            highlights.append(f"Hit calorie target on {cal_hit_days}/{len(fit_rows)} logged days (avg {avg_cal_in} kcal in).")
        if top_tags:
            highlights.append("Top Weird tags: " + ", ".join(f"#{t['tag']} ({t['count']})" for t in top_tags[:3]) + ".")

        summary = {
            "week_start": start_iso,
            "week_end": end_iso,
            "consistency_7d_pct": consistency["overall_consistency_pct"],
            "tasks_due": tasks_due,
            "tasks_done": tasks_done,
            "task_completion_pct": completion_pct,
            "fitness_logged_days": len(fit_rows),
            "fitness_hit_days": cal_hit_days,
            "avg_calories_in": avg_cal_in,
            "avg_calories_required": avg_cal_req,
            "weird_entries_count": weird_count,
            "top_weird_tags": top_tags,
            "portfolio_start_value": port_start,
            "portfolio_end_value": port_end,
            "portfolio_delta": port_delta,
            "highlights": highlights,
        }

        now = utc_now_iso()
        existing = conn.execute(
            "SELECT id, reflection_notes FROM weekly_reviews WHERE week_start = ? AND week_end = ? AND deleted_at IS NULL",
            (start_iso, end_iso),
        ).fetchone()
        if existing:
            rev_id = existing["id"]
            conn.execute(
                "UPDATE weekly_reviews SET summary_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(summary), now, rev_id),
            )
        else:
            rev_id = uuid7()
            conn.execute(
                """
                INSERT INTO weekly_reviews (id, week_start, week_end, summary_json, reflection_notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, '', ?, ?)
                """,
                (rev_id, start_iso, end_iso, json.dumps(summary), now, now),
            )
        row = conn.execute("SELECT * FROM weekly_reviews WHERE id = ?", (rev_id,)).fetchone()
    d = dict(row)
    d["summary"] = json.loads(d.pop("summary_json"))
    return d


def list_weekly_reviews(db_path: Path) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM weekly_reviews WHERE deleted_at IS NULL ORDER BY week_end DESC"
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["summary"] = json.loads(d.pop("summary_json"))
        out.append(d)
    return out


def update_weekly_reflection(db_path: Path, review_id: str, notes: str) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE weekly_reviews SET reflection_notes = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (notes, now, review_id),
        )
        if cur.rowcount == 0:
            raise KeyError("Weekly review not found")
        row = conn.execute("SELECT * FROM weekly_reviews WHERE id = ?", (review_id,)).fetchone()
    d = dict(row)
    d["summary"] = json.loads(d.pop("summary_json"))
    return d


def compute_correlations(db_path: Path, days: int = 30, end_date: str | None = None) -> dict[str, Any]:
    """Discover cross-module patterns across Planner, Fitness, and Weird section logs."""
    end_dt = date.fromisoformat(end_date or local_today_iso())
    start_dt = end_dt - timedelta(days=days - 1)
    start_iso, end_iso = start_dt.isoformat(), end_dt.isoformat()

    with get_conn(db_path) as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM daily_snapshots
                WHERE deleted_at IS NULL AND snapshot_date BETWEEN ? AND ?
                ORDER BY snapshot_date ASC
                """,
                (start_iso, end_iso),
            ).fetchall()
        ]

    active_rows = [
        r for r in rows
        if r["tasks_due"] > 0 or r["calories_in"] > 0 or r["weird_count"] > 0
    ]
    insights: list[dict[str, Any]] = []

    # 1. Busy Calendar Days (>= 3 events) vs Task Completion Rate
    task_days = [r for r in active_rows if int(r["tasks_due"]) > 0]
    busy_days = [r for r in task_days if int(r["events_count"]) >= 3]
    calm_days = [r for r in task_days if int(r["events_count"]) < 3]
    if len(busy_days) >= 2 and len(calm_days) >= 2:
        busy_rate = sum(r["tasks_done"] / r["tasks_due"] for r in busy_days) / len(busy_days) * 100.0
        calm_rate = sum(r["tasks_done"] / r["tasks_due"] for r in calm_days) / len(calm_days) * 100.0
        diff = round(calm_rate - busy_rate, 1)
        if abs(diff) >= 10.0:
            direction = "lower" if diff > 0 else "higher"
            insights.append({
                "id": "calendar-vs-tasks",
                "title": "Meeting Load vs. Task Completion",
                "detail": (
                    f"Task completion is {abs(diff)}% {direction} on heavy calendar days (3+ events: "
                    f"{round(busy_rate, 1)}% vs calm days: {round(calm_rate, 1)}%)."
                ),
                "impact": "high" if abs(diff) >= 25 else "medium",
                "sample_days": len(task_days),
            })

    # 2. Weird Tags vs Calorie Surplus/Deficit
    fit_days = [r for r in active_rows if float(r["calories_in"]) > 0 and float(r["calories_required"]) > 0]
    tag_days_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in fit_days:
        for t in json.loads(r.get("weird_tags_json") or "[]"):
            tag_days_map[t].append(r)

    for tag, tagged in sorted(tag_days_map.items()):
        untagged = [r for r in fit_days if tag not in json.loads(r.get("weird_tags_json") or "[]")]
        if len(tagged) >= 2 and len(untagged) >= 2:
            avg_tagged_delta = sum(float(r["net_calories"]) - float(r["calories_required"]) for r in tagged) / len(tagged)
            avg_untagged_delta = sum(float(r["net_calories"]) - float(r["calories_required"]) for r in untagged) / len(untagged)
            delta_gap = round(avg_tagged_delta - avg_untagged_delta, 1)
            if abs(delta_gap) >= 150.0:
                dir_word = "more" if delta_gap > 0 else "fewer"
                insights.append({
                    "id": f"tag-calories-{tag}",
                    "title": f"#{tag} Days & Calorie Intake",
                    "detail": (
                        f"On days tagged #{tag}, net intake averages {abs(delta_gap)} kcal {dir_word} "
                        f"relative to target compared to other days."
                    ),
                    "impact": "high" if abs(delta_gap) >= 300 else "medium",
                    "sample_days": len(fit_days),
                })

    # 3. Fitness Target Adherence vs Planner Completion
    both_days = [r for r in active_rows if int(r["tasks_due"]) > 0 and float(r["calories_in"]) > 0]
    hit_fit = [r for r in both_days if int(r["fitness_on_target"]) == 1]
    miss_fit = [r for r in both_days if int(r["fitness_on_target"]) == 0]
    if len(hit_fit) >= 2 and len(miss_fit) >= 2:
        hit_task_pct = sum(r["tasks_done"] / r["tasks_due"] for r in hit_fit) / len(hit_fit) * 100.0
        miss_task_pct = sum(r["tasks_done"] / r["tasks_due"] for r in miss_fit) / len(miss_fit) * 100.0
        gap = round(hit_task_pct - miss_task_pct, 1)
        if abs(gap) >= 10.0:
            insights.append({
                "id": "fitness-vs-planner",
                "title": "Nutrition Discipline & Task Follow-Through",
                "detail": (
                    f"Task completion averages {round(hit_task_pct, 1)}% on on-target calorie days vs "
                    f"{round(miss_task_pct, 1)}% on off-target days."
                ),
                "impact": "medium",
                "sample_days": len(both_days),
            })

    return {
        "window_days": days,
        "tracked_days": len(active_rows),
        "data_sufficiency": "sufficient" if len(active_rows) >= 5 else "building",
        "insights": insights,
    }
