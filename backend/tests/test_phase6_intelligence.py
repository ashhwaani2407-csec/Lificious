"""Phase 6 tests: Behavioral Spend Anomaly Detector & Natural-Language Ask-Your-Data Copilot."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    app = create_app(data_dir=tmp_path / "data", db_path=tmp_path / "test.db")
    return TestClient(app)


def test_anomaly_detector_drift_subscriptions_and_leakage(client: TestClient) -> None:
    # Repeating subscription across Oct, Nov, Dec (3 months)
    for d in ["2026-10-05", "2026-11-05", "2026-12-05"]:
        client.post(
            "/api/expenses",
            json={"spend_date": d, "amount": 499, "category": "Subscriptions", "notes": "Streaming"},
        )

    # Baseline 60d Dining (~500/mo): Oct 10 (500) + Nov 10 (500) = 1000 -> 500/30d pace
    client.post("/api/expenses", json={"spend_date": "2026-10-12", "amount": 500, "category": "Dining", "notes": "Lunch"})
    client.post("/api/expenses", json={"spend_date": "2026-11-12", "amount": 500, "category": "Dining", "notes": "Lunch"})

    # Recent 30d Dining spike on weekends + #stress tag -> > 2000 total
    for d in ["2026-12-05", "2026-12-12", "2026-12-19"]:  # Saturdays
        client.post("/api/expenses", json={"spend_date": d, "amount": 1200, "category": "Dining", "notes": "Party"})
        client.post("/api/weird/entries", json={"entry_date": d, "title": "Tired", "payload": {"note": "stress"}, "tags": ["stress"]})

    for d in ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"]:  # Weekdays
        client.post("/api/expenses", json={"spend_date": d, "amount": 200, "category": "Transport", "notes": "Metro"})

    res = client.get("/api/intelligence/anomalies?days=90&end_date=2026-12-20").json()
    ids = {a["id"] for a in res["anomalies"]}
    assert "drift-dining" in ids
    assert "repeating-drains" in ids
    assert "weekend-leakage" in ids
    assert "tag-leakage-stress" in ids
    assert any(r["notes"] == "Streaming" and r["annualized_cost"] == 5988.0 for r in res["repeating_charges"])


def test_nl_copilot_queries_and_quick_capture_question(client: TestClient) -> None:
    client.put("/api/profile", json={"cash_balance": 20000, "expense_limit": 25000})
    client.post("/api/expenses", json={"spend_date": "2026-12-18", "amount": 300, "category": "Dining", "notes": "Fri"})
    client.post("/api/expenses", json={"spend_date": "2026-12-19", "amount": 900, "category": "Dining", "notes": "Sat"})

    infy = client.post("/api/investments/assets", json={"symbol": "INFY", "tax_category": "equity", "manual_price": 1500.0}).json()
    client.post("/api/investments/transactions", json={"asset_id": infy["id"], "tx_type": "buy", "quantity": 10, "unit_price": 1000.0, "tx_date": "2026-06-01"})

    # 1. Weekend vs weekday via Quick Capture '?' prefix
    r1 = client.post("/api/capture", json={"text": "? dining weekends vs weekdays"}).json()
    assert r1["module"] == "copilot"
    assert r1["record"]["intent"] == "weekend_vs_weekday"
    assert "900.00" in r1["record"]["answer"]

    # 2. What-If Sell tax query
    r2 = client.post("/api/copilot/query", json={"query": "tax if I sell 10 INFY", "date": "2026-12-20"}).json()
    assert r2["intent"] == "what_if_sell"
    assert "1,000.00" in r2["answer"]  # STCG 20% on 5000 gain

    # 3. Net Worth query
    r3 = client.post("/api/copilot/query", json={"query": "what is my net worth", "date": "2026-12-20"}).json()
    assert r3["intent"] == "net_worth"
    assert "35,000.00" in r3["answer"]  # 15000 INFY + 20000 cash
