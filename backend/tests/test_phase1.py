"""Phase 1 tests: Planner, recurrence, Weird trackers/encryption, Quick Capture v1, Dashboard."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import get_conn, local_today_iso
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    app = create_app(data_dir=tmp_path / "data", db_path=tmp_path / "test.db")
    return TestClient(app)


def test_planner_crud_and_recurrence(client: TestClient) -> None:
    # Monthly recurrence on Jan 31 should clamp cleanly to Feb 28
    r = client.post(
        "/api/planner/items",
        json={
            "title": "Pay rent",
            "priority": "high",
            "due_date": "2026-01-31",
            "recurrence_rule": "monthly",
            "tags": ["bills"],
        },
    )
    assert r.status_code == 201
    item = r.json()
    assert item["status"] == "pending"

    done_resp = client.patch(f"/api/planner/items/{item['id']}", json={"status": "done"})
    assert done_resp.status_code == 200
    body = done_resp.json()
    assert body["item"]["status"] == "done"
    assert body["next_occurrence"] is not None
    assert body["next_occurrence"]["due_date"] == "2026-02-28"
    assert body["next_occurrence"]["status"] == "pending"


def test_weird_trackers_encryption_and_tag_search(client: TestClient) -> None:
    tr = client.post(
        "/api/weird/trackers",
        json={
            "name": "Dream Log",
            "icon": "*",
            "fields_schema": [{"key": "vivid", "label": "Vivid (1-5)", "type": "rating"}],
            "encrypt_entries": True,
        },
    )
    assert tr.status_code == 201
    tracker_id = tr.json()["id"]

    en = client.post(
        "/api/weird/entries",
        json={
            "tracker_id": tracker_id,
            "entry_date": "2026-12-20",
            "title": "Flying dream",
            "payload": {"vivid": 5, "note": "Over mountain peaks"},
            "tags": ["dream", "Sleep"],
        },
    )
    assert en.status_code == 201
    assert en.json()["is_encrypted"] is True
    assert en.json()["payload"]["vivid"] == 5

    # Verify DB actually stored encrypted ciphertext, not plaintext
    with get_conn(client.app.state.settings.db_path) as conn:
        raw = conn.execute("SELECT payload_raw FROM weird_entries WHERE id = ?", (en.json()["id"],)).fetchone()["payload_raw"]
        assert raw.startswith("enc:v1:")
        assert "mountain" not in raw

    # Tag filter is case-normalized
    filtered = client.get("/api/weird/entries?tag=sleep").json()
    assert len(filtered) == 1
    assert filtered[0]["title"] == "Flying dream"


def test_quick_capture_v1_and_dashboard(client: TestClient) -> None:
    today = local_today_iso()
    r1 = client.post("/api/capture", json={"text": f"t: Call dentist !high @{today} 14:30 #health *weekly"})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["module"] == "planner"
    assert d1["record"]["priority"] == "high"
    assert d1["record"]["start_at"] == f"{today}T14:30:00"
    assert d1["record"]["recurrence_rule"] == "weekly"

    r2 = client.post("/api/capture", json={"text": "w: feeling sluggish after lunch 2/5 #energy #afternoon"})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["module"] == "weird"
    assert d2["record"]["payload"]["rating"] == 2
    assert "energy" in d2["record"]["tags"]

    dash = client.get(f"/api/dashboard/today?date={today}").json()
    assert len(dash["planner"]["tasks_today"]) == 1
    assert dash["snapshot"]["weird_count"] == 1


def test_holidays_builtin_and_custom(client: TestClient) -> None:
    dec = client.get("/api/planner/holidays?start_date=2026-12-01&end_date=2026-12-31&country=IN").json()
    names = {h["name"] for h in dec}
    assert "Christmas Day" in names

    custom = client.post(
        "/api/planner/holidays",
        json={"holiday_date": "2026-12-28", "name": "Year-End PTO", "holiday_type": "personal"},
    )
    assert custom.status_code == 201
    cid = custom.json()["id"]

    dec2 = client.get("/api/planner/holidays?start_date=2026-12-01&end_date=2026-12-31").json()
    assert any(h["id"] == cid and h["holiday_type"] == "personal" for h in dec2)

    del_resp = client.delete(f"/api/planner/holidays/{cid}")
    assert del_resp.status_code == 200

