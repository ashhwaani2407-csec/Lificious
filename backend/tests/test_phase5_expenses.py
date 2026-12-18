"""Phase 5 tests: Expense tracking, user categories/tags, timeframe grouping, targets, loans, net worth."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    app = create_app(data_dir=tmp_path / "data", db_path=tmp_path / "test.db")
    return TestClient(app)


def test_no_prebuilt_categories_and_user_created_grouping(client: TestClient) -> None:
    # Starts completely empty (no pre-built categories or tags)
    assert client.get("/api/expenses/categories").json() == []

    # User creates categories and logs expenses with custom tags
    c1 = client.post("/api/expenses/categories", json={"name": "Dining", "color": "#f59e0b"})
    assert c1.status_code == 201

    e1 = client.post(
        "/api/expenses",
        json={
            "spend_date": "2026-12-20",
            "amount": 1200,
            "category": "Dining",
            "tags": ["weekend", "friends"],
            "notes": "Dinner",
        },
    )
    assert e1.status_code == 201
    e2 = client.post(
        "/api/expenses",
        json={
            "spend_date": "2026-12-18",
            "amount": 800,
            "category": "Cab",
            "tags": ["commute"],
            "notes": "Airport ride",
        },
    )
    assert e2.status_code == 201
    e3 = client.post(
        "/api/expenses",
        json={
            "spend_date": "2026-05-10",
            "amount": 3000,
            "category": "Dining",
            "tags": ["trip"],
            "notes": "Goa",
        },
    )
    assert e3.status_code == 201

    # Weekly (week containing 2026-12-20: Dec 14..20)
    weekly = client.get("/api/expenses/summary?timeframe=weekly&date=2026-12-20").json()
    assert weekly["total_spent"] == 2000.0
    assert len(weekly["trend_series"]) == 7
    by_cat_w = {c["category"]: c for c in weekly["by_category"]}
    assert by_cat_w["Dining"]["share_pct"] == 60.0
    assert by_cat_w["Cab"]["share_pct"] == 40.0

    # Monthly (Dec 2026)
    monthly = client.get("/api/expenses/summary?timeframe=monthly&date=2026-12-20").json()
    assert monthly["total_spent"] == 2000.0
    assert len(monthly["trend_series"]) == 31

    # Yearly (2026 -> includes May + Dec = 5000)
    yearly = client.get("/api/expenses/summary?timeframe=yearly&date=2026-12-20").json()
    assert yearly["total_spent"] == 5000.0
    assert len(yearly["trend_series"]) == 12


def test_top_spend_drivers_and_mom_yoy_comparisons(client: TestClient) -> None:
    # Previous year (2025): 4000 total
    client.post(
        "/api/expenses",
        json={"spend_date": "2025-11-10", "amount": 4000, "category": "Travel", "notes": "Flight"},
    )
    # Previous month (Nov 2026): Dining 500, Rent 1500 -> 2000 total
    client.post(
        "/api/expenses",
        json={"spend_date": "2026-11-12", "amount": 500, "category": "Dining", "notes": "Lunch"},
    )
    client.post(
        "/api/expenses",
        json={"spend_date": "2026-11-01", "amount": 1500, "category": "Rent", "notes": "Nov Rent"},
    )
    # Current month (Dec 2026): Rent 1500, Dining 1000 (600+400), Coffee 200, Snacks 50 -> 2750 total
    client.post("/api/expenses", json={"spend_date": "2026-12-01", "amount": 1500, "category": "Rent", "notes": "Dec Rent"})
    client.post("/api/expenses", json={"spend_date": "2026-12-10", "amount": 600, "category": "Dining", "notes": "Team dinner"})
    client.post("/api/expenses", json={"spend_date": "2026-12-15", "amount": 400, "category": "Dining", "notes": "Sushi"})
    client.post("/api/expenses", json={"spend_date": "2026-12-18", "amount": 200, "category": "Coffee", "notes": "Beans"})
    client.post("/api/expenses", json={"spend_date": "2026-12-19", "amount": 50, "category": "Snacks", "notes": "Chips"})

    m = client.get("/api/expenses/summary?timeframe=monthly&date=2026-12-20").json()
    top_cats = [c["category"] for c in m["top_categories"]]
    assert top_cats == ["Rent", "Dining", "Coffee"]
    assert m["top_categories"][1]["prev_month_amount"] == 500.0
    assert m["top_categories"][1]["mom_pct"] == 100.0  # 500 -> 1000 (+100%)
    assert m["top_categories"][1]["yearly_amount"] == 1500.0

    top_items = [float(x["amount"]) for x in m["top_expenses"]]
    assert top_items == [1500.0, 600.0, 400.0]

    comp = m["comparisons"]
    assert comp["current_month_total"] == 2750.0
    assert comp["previous_month_total"] == 2000.0
    assert comp["mom_delta"] == 750.0
    assert comp["mom_delta_pct"] == 37.5
    assert comp["current_year_total"] == 4750.0
    assert comp["previous_year_total"] == 4000.0
    assert comp["yoy_delta"] == 750.0
    assert comp["yoy_delta_pct"] == 18.8


def test_targets_loans_net_worth_and_quick_capture(client: TestClient) -> None:
    # Configure cash, income, spend limit, savings target, investment target
    client.put(
        "/api/profile",
        json={
            "monthly_income": 150000,
            "cash_balance": 50000,
            "expense_limit": 40000,
            "savings_target": 60000,
            "investment_target": 30000,
        },
    )

    # Buy an asset worth 100000 in Dec 2026
    asset = client.post(
        "/api/investments/assets",
        json={"symbol": "NIFTYBEES", "tax_category": "equity", "manual_price": 250.0},
    ).json()
    client.post(
        "/api/investments/transactions",
        json={"asset_id": asset["id"], "tx_type": "buy", "quantity": 400, "unit_price": 250.0, "tx_date": "2026-12-10"},
    )

    # Log an expense in Dec 2026 + quick-capture expense
    client.post(
        "/api/expenses",
        json={"spend_date": "2026-12-15", "amount": 10000, "category": "Rent", "tags": ["fixed"], "notes": "Flat"},
    )
    qc = client.post("/api/capture", json={"text": "x: coffee 250 @Cafe #morning"}).json()
    assert qc["module"] == "expenses"
    assert qc["record"]["category"] == "Cafe"

    # Add an outstanding loan of 35000
    loan = client.post(
        "/api/expenses/loans",
        json={"name": "Bike Loan", "lender": "HDFC", "principal_amount": 80000, "outstanding_amount": 35000, "interest_rate": 9.5, "emi_amount": 4200},
    )
    assert loan.status_code == 201
    loan_id = loan.json()["id"]

    # Net worth on Today page = Portfolio (100000) + Cash (50000) - Loans (35000) = 115000
    dash = client.get("/api/dashboard/today?date=2026-12-20").json()
    assert dash["wealth"]["portfolio_value"] == 100000.0
    assert dash["wealth"]["cash_balance"] == 50000.0
    assert dash["wealth"]["total_loans"] == 35000.0
    assert dash["wealth"]["net_worth"] == 115000.0

    # Expense summary reflects investment target progress & limit
    summary = client.get("/api/expenses/summary?timeframe=monthly&date=2026-12-20").json()
    assert summary["targets"]["period_invested"] == 100000.0
    assert summary["targets"]["total_loans_outstanding"] == 35000.0
    assert summary["targets"]["limit_used_pct"] > 0

    # Paying down loan updates Net Worth
    client.patch(f"/api/expenses/loans/{loan_id}", json={"outstanding_amount": 25000})
    dash2 = client.get("/api/dashboard/today?date=2026-12-20").json()
    assert dash2["wealth"]["net_worth"] == 125000.0


def test_safe_to_spend_velocity_with_emi_and_weekend_weighting(client: TestClient) -> None:
    # Budget 30000, spent 10000 so far in Dec 2026, upcoming EMI 5000 on Dec 25 -> headroom = 15000
    client.put("/api/profile", json={"expense_limit": 30000})
    client.post(
        "/api/expenses",
        json={"spend_date": "2026-12-05", "amount": 10000, "category": "Living", "notes": "Groceries"},
    )
    client.post(
        "/api/expenses/loans",
        json={"name": "Car EMI", "outstanding_amount": 200000, "emi_amount": 5000, "due_date": "2026-12-25"},
    )

    # Seed historical weekday (~500) vs weekend (~1000) spending -> weekend_weight = 2.0
    for d in ["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19"]:
        client.post("/api/expenses", json={"spend_date": d, "amount": 500, "category": "Food"})
    for d in ["2026-11-21", "2026-11-22"]:
        client.post("/api/expenses", json={"spend_date": d, "amount": 1000, "category": "Food"})

    # 2026-12-20 is Sunday (weekend): 12 days left (Dec 20..31): 3 weekend days (20,26,27) & 9 weekdays
    # Total weight = 9*1 + 3*2 = 15; weekend unit = (15000 / 15) * 2 = 2000.0
    summary = client.get("/api/expenses/summary?timeframe=monthly&date=2026-12-20").json()
    vel = summary["velocity"]
    assert vel["configured"] is True
    assert vel["budget_ceiling"] == 30000.0
    assert vel["spent_so_far"] == 10000.0
    assert vel["upcoming_emis"] == 5000.0
    assert vel["headroom"] == 15000.0
    assert vel["weekend_weight"] == 2.0
    assert vel["safe_today"] == 2000.0
    assert vel["pace_status"] == "on_track"
