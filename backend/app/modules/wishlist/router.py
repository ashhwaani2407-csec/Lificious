"""FastAPI routes for Wishlist (purchases, trips, stock watchlist, goals)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.modules.wishlist import service, stocks_service

router = APIRouter(prefix="/api/wishlist", tags=["wishlist"])
stocks_router = APIRouter(prefix="/api/stock-watchlists", tags=["stock-watchlists"])

WISH_CATEGORY = Literal["purchase", "trip", "stock", "experience", "other"]


class WishCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: WISH_CATEGORY = "purchase"
    priority: Literal["low", "medium", "high"] = "medium"
    status: Literal["active", "ready", "fulfilled"] = "active"
    estimated_cost: float = Field(default=0.0, ge=0)
    saved_amount: float = Field(default=0.0, ge=0)
    symbol: str = ""
    target_buy_price: float | None = Field(default=None, ge=0)
    current_market_price: float | None = Field(default=None, ge=0)
    target_date: str | None = None
    url: str = ""
    tags: list[str] = Field(default_factory=list)
    notes: str = ""
    cooling_off_days: int = Field(default=3, ge=0, le=90)


class WishUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: WISH_CATEGORY | None = None
    priority: Literal["low", "medium", "high"] | None = None
    status: Literal["active", "ready", "fulfilled"] | None = None
    estimated_cost: float | None = Field(default=None, ge=0)
    saved_amount: float | None = Field(default=None, ge=0)
    symbol: str | None = None
    target_buy_price: float | None = Field(default=None, ge=0)
    current_market_price: float | None = Field(default=None, ge=0)
    target_date: str | None = None
    url: str | None = None
    tags: list[str] | None = None
    notes: str | None = None
    cooling_off_days: int | None = Field(default=None, ge=0, le=90)


class AddSavingsRequest(BaseModel):
    amount: float = Field(gt=0)


class FulfillRequest(BaseModel):
    log_expense: bool = False
    expense_category: str = "Wishlist"
    spend_amount: float | None = Field(default=None, ge=0)


@router.get("")
def get_wishlist(
    request: Request,
    category: str | None = None,
    status: str | None = None,
    exclude_stocks: bool = False,
) -> dict[str, Any]:
    return service.list_wishlist(
        request.app.state.settings.db_path,
        category=category,
        status=status,
        exclude_stocks=exclude_stocks,
    )


@router.post("", status_code=201)
def add_wish(payload: WishCreate, request: Request) -> dict[str, Any]:
    return service.create_wish(request.app.state.settings.db_path, payload.model_dump())


@router.patch("/{wish_id}")
def patch_wish(wish_id: str, payload: WishUpdate, request: Request) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields supplied")
    try:
        return service.update_wish(request.app.state.settings.db_path, wish_id, updates)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{wish_id}/add-savings")
def top_up_savings(wish_id: str, payload: AddSavingsRequest, request: Request) -> dict[str, Any]:
    try:
        return service.add_savings(request.app.state.settings.db_path, wish_id, payload.amount)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{wish_id}/fulfill")
def mark_fulfilled(wish_id: str, payload: FulfillRequest, request: Request) -> dict[str, Any]:
    try:
        return service.fulfill_wish(
            request.app.state.settings.db_path,
            wish_id,
            log_expense=payload.log_expense,
            expense_category=payload.expense_category,
            spend_amount=payload.spend_amount,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/refresh-stocks")
def refresh_stocks(request: Request) -> dict[str, Any]:
    return service.refresh_stock_watchlist(request.app.state.settings.db_path)


@router.delete("/{wish_id}")
def remove_wish(wish_id: str, request: Request) -> dict[str, str]:
    if not service.delete_wish(request.app.state.settings.db_path, wish_id):
        raise HTTPException(status_code=404, detail="Wishlist item not found")
    return {"status": "deleted"}


class WatchlistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = ""
    color: str = "#10b981"


class StockWatchAddRequest(BaseModel):
    watchlist_id: str | None = None
    symbol: str = Field(min_length=1, max_length=32)
    company_name: str = ""
    current_price: float | None = Field(default=None, ge=0)
    alert_condition: Literal["below", "above"] = "below"
    alert_price: float | None = Field(default=None, gt=0)
    alert_label: str = ""
    notes: str = ""
    tags: list[str] = Field(default_factory=list)


class StockPricePatch(BaseModel):
    current_price: float = Field(gt=0)


class StockAlertCreate(BaseModel):
    condition: Literal["below", "above"] = "below"
    target_price: float = Field(gt=0)
    label: str = ""


class StockAlertToggle(BaseModel):
    is_active: bool


@stocks_router.get("")
def get_stock_watchlists(request: Request) -> dict[str, Any]:
    return stocks_service.list_stock_watchlists(request.app.state.settings.db_path)


@stocks_router.post("", status_code=201)
def new_stock_watchlist(payload: WatchlistCreate, request: Request) -> dict[str, Any]:
    try:
        return stocks_service.create_watchlist(
            request.app.state.settings.db_path,
            name=payload.name,
            description=payload.description,
            color=payload.color,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@stocks_router.delete("/{watchlist_id}")
def remove_stock_watchlist(watchlist_id: str, request: Request) -> dict[str, str]:
    try:
        if not stocks_service.delete_watchlist(request.app.state.settings.db_path, watchlist_id):
            raise HTTPException(status_code=404, detail="Watchlist not found")
        return {"status": "deleted"}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@stocks_router.post("/stocks", status_code=201)
def add_stock_item(payload: StockWatchAddRequest, request: Request) -> dict[str, Any]:
    try:
        return stocks_service.add_stock_to_watchlist(request.app.state.settings.db_path, payload.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@stocks_router.patch("/stocks/{stock_item_id}/price")
def patch_stock_price(stock_item_id: str, payload: StockPricePatch, request: Request) -> dict[str, Any]:
    try:
        return stocks_service.update_stock_price(request.app.state.settings.db_path, stock_item_id, payload.current_price)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@stocks_router.delete("/stocks/{stock_item_id}")
def remove_stock_item(stock_item_id: str, request: Request) -> dict[str, str]:
    if not stocks_service.delete_stock_from_watchlist(request.app.state.settings.db_path, stock_item_id):
        raise HTTPException(status_code=404, detail="Stock item not found")
    return {"status": "deleted"}


@stocks_router.post("/stocks/{stock_item_id}/alerts", status_code=201)
def add_stock_alert(stock_item_id: str, payload: StockAlertCreate, request: Request) -> dict[str, Any]:
    try:
        return stocks_service.create_stock_alert(
            request.app.state.settings.db_path,
            stock_item_id=stock_item_id,
            condition=payload.condition,
            target_price=payload.target_price,
            label=payload.label,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@stocks_router.patch("/alerts/{alert_id}")
def toggle_alert(alert_id: str, payload: StockAlertToggle, request: Request) -> dict[str, Any]:
    try:
        return stocks_service.toggle_stock_alert(request.app.state.settings.db_path, alert_id, payload.is_active)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@stocks_router.delete("/alerts/{alert_id}")
def remove_alert(alert_id: str, request: Request) -> dict[str, str]:
    if not stocks_service.delete_stock_alert(request.app.state.settings.db_path, alert_id):
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"status": "deleted"}


@stocks_router.post("/refresh")
def refresh_all_stocks(request: Request) -> dict[str, Any]:
    return stocks_service.refresh_all_watchlist_prices(request.app.state.settings.db_path)
