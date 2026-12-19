"""Phase 7 tests: Wishlist categories, affordability, cooling-off, stock buy zone, fulfill to expense."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    app = create_app(data_dir=tmp_path / "data", db_path=tmp_path / "test.db")
    return TestClient(app)


def test_wishlist_lifecycle_affordability_cooling_off_and_stock_buy_zone(client: TestClient) -> None:
    client.put("/api/profile", json={"cash_balance": 10000, "monthly_income": 80000, "expense_limit": 50000})

    # 1. Purchase with cooling-off + savings top-up + fulfill into expense
    dress = client.post(
        "/api/wishlist",
        json={
            "title": "Linen Jacket",
            "category": "purchase",
            "priority": "high",
            "estimated_cost": 4000,
            "cooling_off_days": 3,
            "tags": ["wardrobe"],
        },
    )
    assert dress.status_code == 201
    did = dress.json()["id"]

    # 2. Trip costing 40,000 (> cash 10,000 -> ~1.0 months of 30k surplus)
    trip = client.post(
        "/api/wishlist",
        json={
            "title": "Spiti Road Trip",
            "category": "trip",
            "priority": "medium",
            "estimated_cost": 40000,
            "target_date": "2027-06-15",
        },
    ).json()

    # 3. Stock watchlist item whose market price is <= target_buy_price -> buy_zone_hit!
    stk = client.post(
        "/api/wishlist",
        json={
            "title": "Infosys Watch",
            "category": "stock",
            "symbol": "INFY",
            "target_buy_price": 1150,
            "current_market_price": 1098.9,
        },
    ).json()

    wl = client.get("/api/wishlist").json()
    assert wl["summary"]["active_count"] == 3
    assert wl["summary"]["buy_zone_alerts"] == 1

    items_by_id = {i["id"]: i for i in wl["items"]}
    assert items_by_id[did]["cooling_days_left"] == 3
    assert items_by_id[did]["affordable_now"] is True
    assert items_by_id[trip["id"]]["affordable_now"] is False
    assert items_by_id[trip["id"]]["months_to_fund"] == 1.3
    assert items_by_id[stk["id"]]["buy_zone_hit"] is True

    # Top up savings -> reaches 4000 -> status becomes 'ready'
    topped = client.post(f"/api/wishlist/{did}/add-savings", json={"amount": 4000}).json()
    assert topped["status"] == "ready"

    # Fulfill and log as Expense
    ful = client.post(
        f"/api/wishlist/{did}/fulfill",
        json={"log_expense": True, "expense_category": "Shopping", "spend_amount": 3800},
    ).json()
    assert ful["item"]["status"] == "fulfilled"
    assert ful["logged_expense"]["amount"] == 3800.0
    assert ful["logged_expense"]["category"] == "Shopping"

    # Quick capture 'wish:'
    qc = client.post("/api/capture", json={"text": "wish: Goa Beach Trip 25000 @Trip !high #vacation"}).json()
    assert qc["module"] == "wishlist"
    assert qc["record"]["category"] == "trip"
    assert qc["record"]["estimated_cost"] == 25000.0

    # General wishlist with exclude_stocks=True omits stock rows cleanly
    non_stock = client.get("/api/wishlist?exclude_stocks=true").json()
    assert all(it["category"] != "stock" for it in non_stock["items"])


def test_dedicated_stock_watchlists_and_price_alerts(client: TestClient) -> None:
    # Default watchlist always available
    w0 = client.get("/api/stock-watchlists").json()
    assert w0["summary"]["watchlist_count"] >= 1
    core_id = w0["watchlists"][0]["id"]

    # Create a custom watchlist
    swing = client.post(
        "/api/stock-watchlists",
        json={"name": "Momentum Swing", "description": "Breakout setups", "color": "#06b6d4"},
    )
    assert swing.status_code == 201
    swing_id = swing.json()["id"]

    # Add stock with a 'below' alert inside Core Watchlist
    tcs = client.post(
        "/api/stock-watchlists/stocks",
        json={
            "watchlist_id": core_id,
            "symbol": "TCS",
            "company_name": "Tata Consultancy Services",
            "current_price": 3600,
            "alert_condition": "below",
            "alert_price": 3500,
            "alert_label": "Value Buy",
        },
    )
    assert tcs.status_code == 201
    tcs_item = tcs.json()
    assert tcs_item["triggered_count"] == 0

    # Add a second 'above' breakout alert on TCS
    brk = client.post(
        f"/api/stock-watchlists/stocks/{tcs_item['id']}/alerts",
        json={"condition": "above", "target_price": 3900, "label": "Breakout"},
    ).json()
    assert brk["triggered"] is False

    # Quick capture 'stock: INFY <1600' routes to stock-watchlists
    qcs = client.post("/api/capture", json={"text": "stock: INFY <1600 #it"}).json()
    assert qcs["module"] == "stock-watchlists"
    assert qcs["record"]["symbol"] == "INFY"

    # Drop TCS price below 3500 -> triggers 'below' alert!
    upd = client.patch(
        f"/api/stock-watchlists/stocks/{tcs_item['id']}/price",
        json={"current_price": 3420},
    ).json()
    assert upd["triggered_count"] == 1

    # Add ticker to custom Swing watchlist with triggered 'above' alert
    hl = client.post(
        "/api/stock-watchlists/stocks",
        json={
            "watchlist_id": swing_id,
            "symbol": "NVDA",
            "current_price": 145,
            "alert_condition": "above",
            "alert_price": 140,
            "alert_label": "Breakout Hit",
        },
    ).json()
    assert hl["triggered_count"] == 1

    all_wl = client.get("/api/stock-watchlists").json()
    assert all_wl["summary"]["watchlist_count"] == 2
    assert all_wl["summary"]["triggered_count"] == 2
    assert len(all_wl["triggered_alerts"]) == 2
