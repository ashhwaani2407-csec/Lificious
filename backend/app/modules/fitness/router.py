"""FastAPI routes for Fitness goals, calorie/workout logging, and food presets."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.modules.fitness import service

router = APIRouter(prefix="/api/fitness", tags=["fitness"])


class FitnessLogCreate(BaseModel):
    log_date: str | None = None
    log_type: Literal["intake", "workout"]
    name: str = Field(min_length=1, max_length=200)
    calories: float = Field(ge=0, le=20000)
    protein_g: float = Field(default=0.0, ge=0)
    carbs_g: float = Field(default=0.0, ge=0)
    fat_g: float = Field(default=0.0, ge=0)
    duration_min: float = Field(default=0.0, ge=0)
    notes: str = ""


class FoodPresetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    calories: float = Field(ge=0, le=10000)
    protein_g: float = Field(default=0.0, ge=0)
    carbs_g: float = Field(default=0.0, ge=0)
    fat_g: float = Field(default=0.0, ge=0)
    serving_label: str = "1 serving"


class PresetLogRequest(BaseModel):
    servings: float = Field(default=1.0, gt=0, le=50)
    log_date: str | None = None


@router.get("/summary")
def daily_summary(request: Request, date: str | None = None) -> dict[str, Any]:
    return service.get_daily_summary(request.app.state.settings.db_path, log_date=date)


@router.get("/logs")
def get_logs(request: Request, date: str | None = None) -> list[dict[str, Any]]:
    return service.list_logs(request.app.state.settings.db_path, log_date=date)


@router.post("/logs", status_code=201)
def add_log(payload: FitnessLogCreate, request: Request) -> dict[str, Any]:
    return service.create_log(request.app.state.settings.db_path, payload.model_dump())


@router.delete("/logs/{log_id}")
def remove_log(log_id: str, request: Request) -> dict[str, str]:
    if not service.delete_log(request.app.state.settings.db_path, log_id):
        raise HTTPException(status_code=404, detail="Fitness log not found")
    return {"status": "deleted"}


@router.get("/presets")
def get_presets(request: Request) -> list[dict[str, Any]]:
    return service.list_presets(request.app.state.settings.db_path)


@router.post("/presets", status_code=201)
def add_preset(payload: FoodPresetCreate, request: Request) -> dict[str, Any]:
    return service.create_preset(request.app.state.settings.db_path, payload.model_dump())


@router.post("/presets/{preset_id}/log", status_code=201)
def log_preset(preset_id: str, payload: PresetLogRequest, request: Request) -> dict[str, Any]:
    try:
        return service.log_from_preset(
            request.app.state.settings.db_path,
            preset_id,
            servings=payload.servings,
            log_date=payload.log_date,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/presets/{preset_id}")
def remove_preset(preset_id: str, request: Request) -> dict[str, str]:
    if not service.delete_preset(request.app.state.settings.db_path, preset_id):
        raise HTTPException(status_code=404, detail="Food preset not found")
    return {"status": "deleted"}


@router.get("/food-search")
def food_search(request: Request, q: str = "", online: bool = False) -> list[dict[str, Any]]:
    return service.search_foods(request.app.state.settings.db_path, query=q, online=online)
