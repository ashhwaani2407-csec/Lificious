"""Phase 3 tests: Investments FIFO lots, STCG/LTCG tax engine, harvesting, quick capture, CSV export."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.investments.price_provider import MarketPriceProvider


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    app = create_app(data_dir=tmp_path / "data", db_path=tmp_path / "test.db")
    return TestClient(app)


def test_fifo_stcg_ltcg_and_harvesting(client: TestClient) -> None:
    # Create equity asset INFY and crypto asset BTC
    infy = client.post(
        "/api/investments/assets",
        json={"symbol": "INFY", "name": "Infosys", "tax_category": "equity", "manual_price": 1700.0},
    ).json()
    btc = client.post(
        "/api/investments/assets",
        json={"symbol": "BTC", "name": "Bitcoin", "tax_category": "crypto", "manual_price": 60000.0},
    ).json()

    # Buy INFY lot 1 (>366 days before sell -> LTCG) and lot 2 (<366 days -> STCG)
    client.post(
        "/api/investments/transactions",
        json={"asset_id": infy["id"], "tx_type": "buy", "quantity": 10, "unit_price": 1000.0, "fees": 0.0, "tx_date": "2024-06-01"},
    )
    client.post(
        "/api/investments/transactions",
        json={"asset_id": infy["id"], "tx_type": "buy", "quantity": 10, "unit_price": 1400.0, "fees": 0.0, "tx_date": "2026-01-10"},
    )
    # Sell 15 INFY @ 1600 on 2026-06-15 (India FY 2026: 2026-04-01 .. 2027-03-31)
    # FIFO matches 10 from lot 1 -> +6000 LTCG; 5 from lot 2 -> +1000 STCG; 5 remain @ 1400 cost
    client.post(
        "/api/investments/transactions",
        json={"asset_id": infy["id"], "tx_type": "sell", "quantity": 15, "unit_price": 1600.0, "fees": 0.0, "tx_date": "2026-06-15"},
    )

    # Dividend with TDS
    client.post(
        "/api/investments/transactions",
        json={"asset_id": infy["id"], "tx_type": "dividend", "quantity": 1, "unit_price": 1000.0, "tds_withheld": 100.0, "tx_date": "2026-07-01"},
    )

    # Buy BTC high & sell half at loss (crypto no_loss_offset = True), rest sits as harvesting alert
    client.post(
        "/api/investments/transactions",
        json={"asset_id": btc["id"], "tx_type": "buy", "quantity": 2, "unit_price": 80000.0, "tx_date": "2026-05-01"},
    )
    client.post(
        "/api/investments/transactions",
        json={"asset_id": btc["id"], "tx_type": "sell", "quantity": 1, "unit_price": 70000.0, "tx_date": "2026-08-01"},
    )

    report = client.get("/api/investments/portfolio?fiscal_year=2026&country=IN").json()
    ts = report["tax_summary"]
    assert ts["realized_ltcg"] == 6000.0
    # Realized STCG raw sum includes INFY +1000 and BTC -10000 -> -9000 raw,
    # BUT crypto loss does NOT offset INFY STCG tax! So STCG tax = 20% of 1000 = 200.0
    assert ts["estimated_stcg_tax"] == 200.0
    # LTCG 6000 is under India 125,000 exemption -> 0 LTCG tax
    assert ts["estimated_ltcg_tax"] == 0.0
    # Dividend 1000 * 30% = 300; minus TDS 100 -> total net tax = 200 + 300 - 100 = 400
    assert ts["net_estimated_tax"] == 400.0

    # Open holdings: 5 INFY @ 1700 (8500) + 1 BTC @ 60000 (60000) = 68500
    assert report["portfolio"]["total_market_value"] == 68500.0
    # BTC has unrealized loss of 20000 -> harvesting alert triggered
    alerts = report["portfolio"]["harvesting_alerts"]
    assert len(alerts) == 1
    assert alerts[0]["symbol"] == "BTC"
    assert alerts[0]["unrealized_loss"] == 20000.0

    # CSV Export contains both realized symbols and summary
    csv_resp = client.get("/api/investments/tax-export.csv?fiscal_year=2026&country=IN")
    assert csv_resp.status_code == 200
    assert "INFY" in csv_resp.text
    assert "Net Estimated Tax,400.0" in csv_resp.text


def test_quick_capture_investment(client: TestClient) -> None:
    r = client.post("/api/capture", json={"text": "i: buy AAPL 2@190 fee 4"})
    assert r.status_code == 200
    data = r.json()
    assert data["module"] == "investments"
    assert data["record"]["quantity"] == 2.0
    assert data["record"]["fees"] == 4.0

    portfolio = client.get("/api/investments/portfolio").json()["portfolio"]
    assert len(portfolio["holdings"]) == 1
    assert portfolio["holdings"][0]["symbol"] == "AAPL"
    assert portfolio["holdings"][0]["avg_cost"] == 192.0


def test_allocation_by_class_commodity_fd_and_nse_candidates(client: TestClient) -> None:
    assert MarketPriceProvider._candidate_symbols("INFY", "equity", "INR", "IN") == ["INFY.NS", "INFY.BO", "INFY"]
    assert MarketPriceProvider._candidate_symbols("BTC", "crypto", "INR", "IN") == ["BTC-USD", "BTC"]
    assert MarketPriceProvider._candidate_symbols("GOLD!", "commodity", "INR", "IN") == []

    gold = client.post(
        "/api/investments/assets",
        json={"symbol": "GOLD", "name": "Physical Gold", "tax_category": "commodity", "manual_price": 75000.0},
    ).json()
    fd = client.post(
        "/api/investments/assets",
        json={"symbol": "SBI-FD", "name": "SBI FD", "tax_category": "fd"},
    ).json()

    client.post(
        "/api/investments/transactions",
        json={"asset_id": gold["id"], "tx_type": "buy", "quantity": 1, "unit_price": 70000.0, "tx_date": "2026-05-01"},
    )
    client.post(
        "/api/investments/transactions",
        json={"asset_id": fd["id"], "tx_type": "buy", "quantity": 1, "unit_price": 25000.0, "tx_date": "2026-05-01"},
    )

    rep = client.get("/api/investments/portfolio?fiscal_year=2026&country=IN").json()["portfolio"]
    assert rep["total_market_value"] == 100000.0
    assert rep["prices_needed"] == ["SBI-FD"]
    alloc = {a["tax_category"]: a["allocation_pct"] for a in rep["allocation_by_class"]}
    assert alloc["commodity"] == 75.0
    assert alloc["fd"] == 25.0


def test_fd_compound_interest_quarterly_and_annually(client: TestClient) -> None:
    # P=100000, r=8% p.a., 12 months
    q = client.get("/api/investments/fd-calculate?principal=100000&rate=8&tenure_months=12&compounding=quarterly").json()
    a = client.get("/api/investments/fd-calculate?principal=100000&rate=8&tenure_months=12&compounding=annually").json()
    assert a["maturity_amount"] == 108000.0
    assert a["maturity_interest"] == 8000.0
    # Quarterly (1 + 0.02)^4 = 1.08243216 -> 108243.22
    assert q["maturity_amount"] == 108243.22
    assert q["maturity_interest"] == 8243.22

    # Create FD asset with formula fields and deposit 6 months ago
    fd_asset = client.post(
        "/api/investments/assets",
        json={
            "symbol": "HDFC-FD1",
            "name": "HDFC Fixed Deposit",
            "tax_category": "fd",
            "fd_interest_rate": 8.0,
            "fd_tenure_months": 12,
            "fd_compounding": "quarterly",
        },
    ).json()
    client.post(
        "/api/investments/transactions",
        json={"asset_id": fd_asset["id"], "tx_type": "buy", "quantity": 1, "unit_price": 100000.0, "tx_date": "2026-06-20"},
    )
    rep = client.get("/api/investments/portfolio").json()["portfolio"]
    holding = next(h for h in rep["holdings"] if h["symbol"] == "HDFC-FD1")
    assert holding["price_source"] == "fd_formula"
    assert holding["needs_price_update"] is False
    assert holding["market_value"] > 100000.0
    assert holding["fd_details"]["maturity_amount"] == 108243.22


def test_what_if_sell_simulator_and_rebalance_plan(client: TestClient) -> None:
    # Buy 10 INFY on 2026-01-10 @ 1000; simulate selling 10 on 2026-12-20 @ 1500
    # Holding = 344 days (<366d STCG); gain = 5000 -> STCG tax 20% = 1000;
    # Holding until 2027-01-11 (22 days later) converts to LTCG (0 tax under 1.25L exemption!)
    infy = client.post(
        "/api/investments/assets",
        json={"symbol": "INFY", "tax_category": "equity", "manual_price": 1500.0},
    ).json()
    client.post(
        "/api/investments/transactions",
        json={"asset_id": infy["id"], "tx_type": "buy", "quantity": 10, "unit_price": 1000.0, "tx_date": "2026-01-10"},
    )

    sim = client.get(
        f"/api/investments/simulate-sell?asset_id={infy['id']}&quantity=10&sell_price=1500&sell_date=2026-12-20"
    ).json()
    assert sim["total_gain"] == 5000.0
    assert sim["stcg_gain"] == 5000.0
    assert sim["estimated_tax_today"] == 1000.0
    assert sim["estimated_tax_if_waited"] == 0.0
    assert sim["tax_savings_if_waited"] == 1000.0
    assert sim["days_to_wait"] == 22
    assert sim["recommended_wait_date"] == "2027-01-11"

    # Rebalance plan: currently 100% equity (15,000), target 60% equity / 40% fd with 10,000 surplus
    # Projected total = 25,000 -> target equity 15,000 (0 shortfall), target fd 10,000 (10,000 shortfall)
    reb = client.post(
        "/api/investments/rebalance-plan",
        json={"target_weights": {"equity": 60, "fd": 40}, "new_surplus": 10000},
    ).json()
    rows = {r["tax_category"]: r for r in reb["rows"]}
    assert rows["equity"]["recommended_buy"] == 0.0
    assert rows["fd"]["recommended_buy"] == 10000.0
    assert rows["fd"]["post_rebalance_pct"] == 40.0


