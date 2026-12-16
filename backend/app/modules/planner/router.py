"""FastAPI routes for To-Do lists, calendar events, and recurrence."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.modules.planner import holidays as holiday_service
from app.modules.planner import service

router = APIRouter(prefix="/api/planner", tags=["planner"])


class PlannerItemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    notes: str = ""
    status: Literal["pending", "done", "snoozed"] = "pending"
    priority: Literal["low", "medium", "high"] = "medium"
    due_date: str | None = None
    start_at: str | None = None
    end_at: str | None = None
    is_event: bool = False
    recurrence_rule: Literal["daily", "weekly", "monthly"] | None = None
    tags: list[str] = Field(default_factory=list)
    billable: bool = False


class PlannerItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    notes: str | None = None
    status: Literal["pending", "done", "snoozed"] | None = None
    priority: Literal["low", "medium", "high"] | None = None
    due_date: str | None = None
    start_at: str | None = None
    end_at: str | None = None
    is_event: bool | None = None
    recurrence_rule: Literal["daily", "weekly", "monthly"] | None = None
    tags: list[str] | None = None
    billable: bool | None = None


class HolidayCreate(BaseModel):
    holiday_date: str
    name: str = Field(min_length=1, max_length=150)
    holiday_type: Literal["national", "festival", "observance", "personal"] = "personal"
    notes: str = ""


@router.get("/items")
def list_items(
    request: Request,
    start_date: str | None = None,
    end_date: str | None = None,
    status: str | None = None,
    unscheduled: bool | None = None,
) -> list[dict[str, Any]]:
    return service.list_planner_items(
        request.app.state.settings.db_path,
        start_date=start_date,
        end_date=end_date,
        status=status,
        unscheduled=unscheduled,
    )


@router.get("/today")
def today_summary(request: Request, date: str | None = None) -> dict[str, Any]:
    return service.get_today_planner_summary(request.app.state.settings.db_path, target_date=date)


@router.post("/items", status_code=201)
def create_item(payload: PlannerItemCreate, request: Request) -> dict[str, Any]:
    return service.create_planner_item(request.app.state.settings.db_path, payload.model_dump())


@router.patch("/items/{item_id}")
def patch_item(item_id: str, payload: PlannerItemUpdate, request: Request) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields supplied to update")
    try:
        updated, spawned = service.update_planner_item(
            request.app.state.settings.db_path, item_id, updates
        )
        return {"item": updated, "next_occurrence": spawned}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/items/{item_id}")
def remove_item(item_id: str, request: Request) -> dict[str, str]:
    ok = service.delete_planner_item(request.app.state.settings.db_path, item_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Planner item not found")
    return {"status": "deleted"}


@router.get("/holidays")
def get_holidays(
    request: Request,
    start_date: str | None = None,
    end_date: str | None = None,
    country: str | None = None,
) -> list[dict[str, Any]]:
    return holiday_service.list_holidays(
        request.app.state.settings.db_path,
        start_date=start_date,
        end_date=end_date,
        country_code=country,
    )


@router.post("/holidays", status_code=201)
def add_holiday(payload: HolidayCreate, request: Request) -> dict[str, Any]:
    return holiday_service.create_holiday(request.app.state.settings.db_path, payload.model_dump())


@router.delete("/holidays/{holiday_id}")
def remove_holiday(holiday_id: str, request: Request) -> dict[str, str]:
    if not holiday_service.delete_holiday(request.app.state.settings.db_path, holiday_id):
        raise HTTPException(status_code=404, detail="Custom holiday not found")
    return {"status": "deleted"}
