"""Phase 4 tests: Weekly Review digest, Cross-Module Correlations, and Bot Webhook."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    app = create_app(data_dir=tmp_path / "data", db_path=tmp_path / "test.db")
    return TestClient(app)


def test_weekly_review_and_reflection(client: TestClient) -> None:
    # Log activity across a 7-day window ending 2026-12-20
    t = client.post("/api/planner/items", json={"title": "Ship v1", "due_date": "2026-12-19"}).json()
    client.patch(f"/api/planner/items/{t['id']}", json={"status": "done"})
    client.post(
        "/api/weird/entries",
        json={"entry_date": "2026-12-19", "title": "Deep focus", "payload": {"note": "Great flow"}, "tags": ["flow"]},
    )

    rev = client.get("/api/intelligence/weekly-review/current?end_date=2026-12-20").json()
    assert rev["summary"]["tasks_done"] == 1
    assert rev["summary"]["weird_entries_count"] == 1
    assert rev["summary"]["top_weird_tags"][0]["tag"] == "flow"

    # Save reflection notes
    upd = client.patch(
        f"/api/intelligence/weekly-reviews/{rev['id']}",
        json={"reflection_notes": "Keep mornings free for deep work."},
    )
    assert upd.status_code == 200
    assert upd.json()["reflection_notes"] == "Keep mornings free for deep work."


def test_cross_module_correlations(client: TestClient) -> None:
    prof = client.get("/api/profile").json()
    req_cal = prof["nutrition_targets"]["required_calories"]

    # 2 stressed days with high calorie surplus + low task completion + 3 events
    for d in ["2026-12-10", "2026-12-11"]:
        for i in range(3):
            client.post("/api/planner/items", json={"title": f"Meet {i}", "is_event": True, "due_date": d})
        client.post("/api/planner/items", json={"title": "Main task", "due_date": d})  # left pending
        client.post("/api/fitness/logs", json={"log_date": d, "log_type": "intake", "name": "Binge", "calories": req_cal + 700})
        client.post("/api/weird/entries", json={"entry_date": d, "title": "Overloaded", "payload": {"note": "stressed"}, "tags": ["stress"]})

    # 3 calm days on target with completed tasks
    for d in ["2026-12-12", "2026-12-13", "2026-12-14"]:
        tk = client.post("/api/planner/items", json={"title": "Deep work", "due_date": d}).json()
        client.patch(f"/api/planner/items/{tk['id']}", json={"status": "done"})
        client.post("/api/fitness/logs", json={"log_date": d, "log_type": "intake", "name": "Clean", "calories": req_cal})
        client.post("/api/weird/entries", json={"entry_date": d, "title": "Calm", "payload": {"note": "good"}, "tags": ["calm"]})

    corr = client.get("/api/intelligence/correlations?days=30&end_date=2026-12-20").json()
    assert corr["data_sufficiency"] == "sufficient"
    insight_ids = {i["id"] for i in corr["insights"]}
    assert "calendar-vs-tasks" in insight_ids
    assert "tag-calories-stress" in insight_ids


def test_bot_webhook_auth_and_routing(client: TestClient) -> None:
    bad = client.post("/api/ingest/bot", json={"text": "t: check milk"}, headers={"X-Bot-Secret": "wrong"})
    assert bad.status_code == 401

    client.put("/api/profile", json={"bot_secret": "my-tg-secret"})
    ok = client.post(
        "/api/ingest/bot",
        json={"text": "f: espresso oats 380 kcal p18", "sender": "telegram"},
        headers={"X-Bot-Secret": "my-tg-secret"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["module"] == "fitness"
    assert body["source"] == "bot:telegram"
    assert body["record"]["calories"] == 380.0
