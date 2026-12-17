"""Fitness logging, meal presets, and daily calorie/macro summary service."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.snapshots import refresh_snapshot
from app.database import get_conn, local_today_iso, utc_now_iso, uuid7
from app.modules.fitness.calculator import compute_nutrition_targets
from app.modules.fitness.food_provider import OpenFoodFactsAdapter


def create_log(db_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    """Insert an intake or workout fitness log and update daily_snapshots."""
    now = utc_now_iso()
    lid = uuid7()
    log_date = data.get("log_date") or local_today_iso()

    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO fitness_logs (
                id, log_date, log_type, name, calories, protein_g, carbs_g, fat_g,
                duration_min, notes, created_at, updated_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                lid,
                log_date,
                data["log_type"],
                data["name"].strip(),
                float(data["calories"]),
                float(data.get("protein_g", 0.0)),
                float(data.get("carbs_g", 0.0)),
                float(data.get("fat_g", 0.0)),
                float(data.get("duration_min", 0.0)),
                data.get("notes", ""),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM fitness_logs WHERE id = ?", (lid,)).fetchone()
        created = dict(row)

    refresh_snapshot(db_path, log_date)
    return created


def list_logs(db_path: Path, log_date: str | None = None) -> list[dict[str, Any]]:
    target = log_date or local_today_iso()
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM fitness_logs
            WHERE deleted_at IS NULL AND log_date = ?
            ORDER BY created_at DESC
            """,
            (target,),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_log(db_path: Path, log_id: str) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT log_date FROM fitness_logs WHERE id = ? AND deleted_at IS NULL",
            (log_id,),
        ).fetchone()
        if not row:
            return False
        conn.execute(
            "UPDATE fitness_logs SET deleted_at = ?, updated_at = ? WHERE id = ?",
            (now, now, log_id),
        )
        log_date = row["log_date"]
    refresh_snapshot(db_path, log_date)
    return True


def list_presets(db_path: Path) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM food_presets WHERE deleted_at IS NULL ORDER BY name ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def create_preset(db_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    pid = uuid7()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO food_presets (
                id, name, calories, protein_g, carbs_g, fat_g, serving_label,
                created_at, updated_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                pid,
                data["name"].strip(),
                float(data["calories"]),
                float(data.get("protein_g", 0.0)),
                float(data.get("carbs_g", 0.0)),
                float(data.get("fat_g", 0.0)),
                data.get("serving_label", "1 serving"),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM food_presets WHERE id = ?", (pid,)).fetchone()
    return dict(row)


def delete_preset(db_path: Path, preset_id: str) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE food_presets SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (now, now, preset_id),
        )
        return cur.rowcount > 0


def log_from_preset(db_path: Path, preset_id: str, servings: float = 1.0, log_date: str | None = None) -> dict[str, Any]:
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM food_presets WHERE id = ? AND deleted_at IS NULL",
            (preset_id,),
        ).fetchone()
    if not row:
        raise KeyError("Food preset not found")
    p = dict(row)
    mult = float(servings)
    label = f"{p['name']}" if mult == 1.0 else f"{p['name']} ({mult:g}x)"
    return create_log(
        db_path,
        {
            "log_date": log_date or local_today_iso(),
            "log_type": "intake",
            "name": label,
            "calories": round(float(p["calories"]) * mult, 1),
            "protein_g": round(float(p["protein_g"]) * mult, 1),
            "carbs_g": round(float(p["carbs_g"]) * mult, 1),
            "fat_g": round(float(p["fat_g"]) * mult, 1),
        },
    )


def search_foods(db_path: Path, query: str, online: bool = False) -> list[dict[str, Any]]:
    needle = query.strip().lower()
    presets = list_presets(db_path)
    matches = [
        {**p, "source": "preset"}
        for p in presets
        if not needle or needle in p["name"].lower()
    ]
    if online and needle:
        matches.extend(OpenFoodFactsAdapter.search(query, limit=5))
    return matches


def get_daily_summary(db_path: Path, log_date: str | None = None) -> dict[str, Any]:
    target = log_date or local_today_iso()
    snap = refresh_snapshot(db_path, target)
    logs = list_logs(db_path, target)
    with get_conn(db_path) as conn:
        prof = dict(conn.execute("SELECT * FROM user_profile WHERE id = 'default'").fetchone())
    targets = compute_nutrition_targets(prof)

    intake_logs = [l for l in logs if l["log_type"] == "intake"]
    workout_logs = [l for l in logs if l["log_type"] == "workout"]

    protein_in = round(sum(float(l["protein_g"]) for l in intake_logs), 1)
    carbs_in = round(sum(float(l["carbs_g"]) for l in intake_logs), 1)
    fat_in = round(sum(float(l["fat_g"]) for l in intake_logs), 1)

    req = float(targets["required_calories"])
    cal_in = float(snap["calories_in"])
    cal_burned = float(snap["calories_burned"])
    remaining = round(req - cal_in + cal_burned, 1)

    return {
        "date": target,
        "targets": targets,
        "calories_in": cal_in,
        "calories_burned": cal_burned,
        "net_calories": float(snap["net_calories"]),
        "remaining_calories": remaining,
        "on_target": bool(snap["fitness_on_target"]),
        "macros_in": {
            "protein_g": protein_in,
            "carbs_g": carbs_in,
            "fat_g": fat_in,
        },
        "intake_logs": intake_logs,
        "workout_logs": workout_logs,
    }
