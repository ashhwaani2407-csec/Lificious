"""FastAPI routes for Investments portfolio, transactions, tax summary, and CSV export."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.modules.investments import optimizer, service
from app.modules.investments.tax_engine import compute_fd_projection, render_tax_csv

router = APIRouter(prefix="/api/investments", tags=["investments"])


TAX_CATEGORY_LITERAL = Literal[
    "equity",
    "mutual_fund",
    "commodity",
    "fd",
    "debt",
    "crypto",
    "real_estate",
    "other",
]


class AssetCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    name: str | None = None
    tax_category: TAX_CATEGORY_LITERAL = "equity"
    currency: str = "INR"
    manual_price: float | None = Field(default=None, ge=0)
    fd_interest_rate: float | None = Field(default=None, ge=0, le=100)
    fd_tenure_months: int | None = Field(default=None, ge=1, le=600)
    fd_compounding: Literal["quarterly", "annually"] | None = None


class AssetUpdate(BaseModel):
    name: str | None = None
    tax_category: TAX_CATEGORY_LITERAL | None = None
    manual_price: float | None = Field(default=None, ge=0)
    fd_interest_rate: float | None = Field(default=None, ge=0, le=100)
    fd_tenure_months: int | None = Field(default=None, ge=1, le=600)
    fd_compounding: Literal["quarterly", "annually"] | None = None


class TransactionCreate(BaseModel):
    asset_id: str
    tx_type: Literal["buy", "sell", "dividend", "interest"]
    quantity: float = Field(gt=0)
    unit_price: float = Field(ge=0)
    fees: float = Field(default=0.0, ge=0)
    tds_withheld: float = Field(default=0.0, ge=0)
    tx_date: str | None = None
    notes: str = ""


class TaxRuleUpdate(BaseModel):
    rules: dict[str, Any]


class RebalanceRequest(BaseModel):
    target_weights: dict[str, float]
    new_surplus: float = Field(default=0.0, ge=0)


@router.get("/portfolio")
def get_portfolio(request: Request, fiscal_year: int | None = None, country: str | None = None) -> dict[str, Any]:
    return service.get_portfolio_and_tax_report(
        request.app.state.settings.db_path,
        fiscal_year=fiscal_year,
        country_code=country,
    )


@router.post("/assets", status_code=201)
def create_or_update_asset(payload: AssetCreate, request: Request) -> dict[str, Any]:
    return service.upsert_asset(request.app.state.settings.db_path, payload.model_dump(exclude_none=True))


@router.patch("/assets/{asset_id}")
def patch_asset(asset_id: str, payload: AssetUpdate, request: Request) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields supplied")
    try:
        return service.update_asset(request.app.state.settings.db_path, asset_id, updates)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/assets/refresh-prices")
def refresh_prices(request: Request) -> dict[str, Any]:
    return service.refresh_market_prices(request.app.state.settings.db_path)


@router.get("/transactions")
def list_tx(request: Request) -> list[dict[str, Any]]:
    return service.list_transactions(request.app.state.settings.db_path)


@router.post("/transactions", status_code=201)
def add_tx(payload: TransactionCreate, request: Request) -> dict[str, Any]:
    try:
        return service.record_transaction(request.app.state.settings.db_path, payload.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/transactions/{tx_id}")
def remove_tx(tx_id: str, request: Request) -> dict[str, str]:
    if not service.delete_transaction(request.app.state.settings.db_path, tx_id):
        raise HTTPException(status_code=404, detail="Transaction not found")
    return {"status": "deleted"}


@router.get("/tax-rules")
def list_tax_rules(request: Request) -> list[dict[str, Any]]:
    return service.get_tax_rules(request.app.state.settings.db_path)


@router.put("/tax-rules/{country_code}")
def put_tax_rule(country_code: str, payload: TaxRuleUpdate, request: Request) -> dict[str, Any]:
    return service.update_tax_rule(request.app.state.settings.db_path, country_code, payload.rules)


@router.get("/fd-calculate")
def calculate_fd(
    principal: float,
    rate: float,
    tenure_months: int,
    compounding: Literal["quarterly", "annually"] = "quarterly",
    deposit_date: str | None = None,
) -> dict[str, Any]:
    """Calculate compound interest FD returns using A = P * (1 + r/n)^(n*t)."""
    return compute_fd_projection(
        principal=principal,
        rate_pct=rate,
        tenure_months=tenure_months,
        compounding=compounding,
        deposit_date=deposit_date,
    )


@router.get("/simulate-sell")
def simulate_sell_tax(
    request: Request,
    asset_id: str,
    quantity: float,
    sell_price: float,
    sell_date: str | None = None,
    fees: float = 0.0,
) -> dict[str, Any]:
    """Simulate FIFO lots, STCG/LTCG tax, and LTCG wait savings before selling."""
    try:
        return optimizer.simulate_sell(
            request.app.state.settings.db_path,
            asset_id=asset_id,
            quantity=quantity,
            sell_price=sell_price,
            sell_date_str=sell_date,
            fees=fees,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/rebalance-plan")
def rebalance_plan(payload: RebalanceRequest, request: Request) -> dict[str, Any]:
    """Compute portfolio allocation drift and zero-tax surplus deployment."""
    try:
        return optimizer.compute_rebalance_plan(
            request.app.state.settings.db_path,
            target_weights=payload.target_weights,
            new_surplus=payload.new_surplus,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/tax-export.csv")
def export_tax_csv(request: Request, fiscal_year: int | None = None, country: str | None = None) -> PlainTextResponse:
    report = service.get_portfolio_and_tax_report(
        request.app.state.settings.db_path,
        fiscal_year=fiscal_year,
        country_code=country,
    )
    csv_body = render_tax_csv(report)
    return PlainTextResponse(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="tax-report-FY{report["fiscal_year"]}.csv"'},
    )
