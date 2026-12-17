"""Phase 2 tests: Fitness BMR/TDEE, meal presets, workout balance, quick capture, consistency %."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.snapshots import get_rolling_consistency
from app.database import local_today_iso
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    app = create_app(data_dir=tmp_path / "data", db_path=tmp_path / "test.db")
    return TestClient(app)


def test_fitness_calorie_balance_and_presets(client: TestClient) -> None:
    prof = client.put(
        "/api/profile",
        json={"age": 30, "sex": "male", "height_cm": 175, "weight_kg": 70, "activity_level": "moderate", "fitness_goal": "maintain"},
    ).json()
    req_cal = prof["nutrition_targets"]["required_calories"]
    assert req_cal > 2000

    today = local_today_iso()
    # Create preset and log 1.5 servings
    preset = client.post(
        "/api/fitness/presets",
        json={"name": "Oats Bowl", "calories": 400, "protein_g": 20, "carbs_g": 55, "fat_g": 10},
    ).json()
    logged = client.post(f"/api/fitness/presets/{preset['id']}/log", json={"servings": 1.5, "log_date": today})
    assert logged.status_code == 201
    assert logged.json()["calories"] == 600.0

    # Quick capture food + workout (also logs to local_today_iso())
    f_cap = client.post("/api/capture", json={"text": "f: paneer rice 700 kcal p35 c60 f20"})
    assert f_cap.status_code == 200
    assert f_cap.json()["module"] == "fitness"

    w_cap = client.post("/api/capture", json={"text": "wo: cycling 300 kcal 40m"})
    assert w_cap.status_code == 200
    assert w_cap.json()["action"] == "logged_workout"

    summary = client.get(f"/api/fitness/summary?date={today}").json()
    assert summary["calories_in"] == 1300.0
    assert summary["calories_burned"] == 300.0
    assert summary["remaining_calories"] == round(req_cal - 1300.0 + 300.0, 1)


def test_rolling_consistency_multi_day(client: TestClient) -> None:
    prof = client.get("/api/profile").json()
    req_cal = prof["nutrition_targets"]["required_calories"]

    # Day 1: Both Planner (1/1 done) and Fitness (exact required kcal) hit target
    t1 = client.post("/api/planner/items", json={"title": "Workout", "due_date": "2026-12-18"}).json()
    client.patch(f"/api/planner/items/{t1['id']}", json={"status": "done"})
    client.post(
        "/api/fitness/logs",
        json={"log_date": "2026-12-18", "log_type": "intake", "name": "Balanced day", "calories": req_cal},
    )

    # Day 2: Both miss target (0/1 done, over-ate by +1500 kcal)
    client.post("/api/planner/items", json={"title": "Read", "due_date": "2026-12-19"})
    client.post(
        "/api/fitness/logs",
        json={"log_date": "2026-12-19", "log_type": "intake", "name": "Cheat day", "calories": req_cal + 1500},
    )

    cons = get_rolling_consistency(client.app.state.settings.db_path, days=7, end_date="2026-12-20")
    assert cons["fitness_logged_days"] == 2
    assert cons["fitness_hit_days"] == 1
    assert cons["fitness_consistency_pct"] == 50.0
    assert cons["planner_active_days"] == 2
    assert cons["planner_hit_days"] == 1
    assert cons["planner_consistency_pct"] == 50.0
    assert cons["overall_consistency_pct"] == 50.0
