"""FastAPI routes for Expenses, custom Categories/Tags, Targets, and Loans."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.modules.expenses import service

router = APIRouter(prefix="/api/expenses", tags=["expenses"])


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    color: str | None = None


class ExpenseCreate(BaseModel):
    spend_date: str | None = None
    amount: float = Field(gt=0)
    category: str = Field(min_length=1, max_length=80)
    tags: list[str] = Field(default_factory=list)
    notes: str = ""


class LoanCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    lender: str = ""
    principal_amount: float | None = Field(default=None, ge=0)
    outstanding_amount: float = Field(ge=0)
    interest_rate: float = Field(default=0.0, ge=0, le=100)
    emi_amount: float = Field(default=0.0, ge=0)
    due_date: str | None = None
    notes: str = ""


class LoanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    lender: str | None = None
    principal_amount: float | None = Field(default=None, ge=0)
    outstanding_amount: float | None = Field(default=None, ge=0)
    interest_rate: float | None = Field(default=None, ge=0, le=100)
    emi_amount: float | None = Field(default=None, ge=0)
    due_date: str | None = None
    notes: str | None = None


@router.get("/categories")
def get_categories(request: Request) -> list[dict[str, Any]]:
    return service.list_categories(request.app.state.settings.db_path)


@router.post("/categories", status_code=201)
def add_category(payload: CategoryCreate, request: Request) -> dict[str, Any]:
    try:
        return service.create_category(request.app.state.settings.db_path, payload.name, payload.color)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/categories/{category_id}")
def remove_category(category_id: str, request: Request) -> dict[str, str]:
    if not service.delete_category(request.app.state.settings.db_path, category_id):
        raise HTTPException(status_code=404, detail="Category not found")
    return {"status": "deleted"}


@router.get("/summary")
def read_summary(
    request: Request,
    timeframe: Literal["weekly", "monthly", "yearly"] = "monthly",
    date: str | None = None,
) -> dict[str, Any]:
    return service.get_expense_summary(
        request.app.state.settings.db_path,
        timeframe=timeframe,
        anchor_date=date,
    )


@router.get("")
def list_items(
    request: Request,
    start_date: str | None = None,
    end_date: str | None = None,
    category: str | None = None,
    tag: str | None = None,
) -> list[dict[str, Any]]:
    return service.list_expenses(
        request.app.state.settings.db_path,
        start_date=start_date,
        end_date=end_date,
        category=category,
        tag=tag,
    )


@router.post("", status_code=201)
def add_expense(payload: ExpenseCreate, request: Request) -> dict[str, Any]:
    try:
        return service.create_expense(request.app.state.settings.db_path, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{expense_id}")
def remove_expense(expense_id: str, request: Request) -> dict[str, str]:
    if not service.delete_expense(request.app.state.settings.db_path, expense_id):
        raise HTTPException(status_code=404, detail="Expense not found")
    return {"status": "deleted"}


@router.get("/loans")
def get_loans(request: Request) -> list[dict[str, Any]]:
    return service.list_loans(request.app.state.settings.db_path)


@router.post("/loans", status_code=201)
def add_loan(payload: LoanCreate, request: Request) -> dict[str, Any]:
    data = payload.model_dump()
    if data["principal_amount"] is None:
        data["principal_amount"] = data["outstanding_amount"]
    return service.create_loan(request.app.state.settings.db_path, data)


@router.patch("/loans/{loan_id}")
def patch_loan(loan_id: str, payload: LoanUpdate, request: Request) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields supplied")
    try:
        return service.update_loan(request.app.state.settings.db_path, loan_id, updates)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/loans/{loan_id}")
def remove_loan(loan_id: str, request: Request) -> dict[str, str]:
    if not service.delete_loan(request.app.state.settings.db_path, loan_id):
        raise HTTPException(status_code=404, detail="Loan not found")
    return {"status": "deleted"}
