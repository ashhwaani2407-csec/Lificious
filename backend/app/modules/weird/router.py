"""FastAPI routes for Weird custom trackers and flexible entries."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.modules.weird import service

router = APIRouter(prefix="/api/weird", tags=["weird"])


class WeirdFieldDef(BaseModel):
    key: str = Field(min_length=1, max_length=60)
    label: str = Field(min_length=1, max_length=80)
    type: Literal["text", "number", "rating", "boolean"] = "text"


class WeirdTrackerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    icon: str = "~"
    fields_schema: list[WeirdFieldDef] = Field(default_factory=list)
    encrypt_entries: bool = False
    pinned: bool = True


class WeirdEntryCreate(BaseModel):
    tracker_id: str | None = None
    entry_date: str | None = None
    title: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)
    encrypt: bool | None = None


@router.get("/trackers")
def list_trackers(request: Request) -> list[dict[str, Any]]:
    return service.list_trackers(request.app.state.settings.db_path)


@router.post("/trackers", status_code=201)
def create_tracker(payload: WeirdTrackerCreate, request: Request) -> dict[str, Any]:
    return service.create_tracker(request.app.state.settings.db_path, payload.model_dump())


@router.delete("/trackers/{tracker_id}")
def delete_tracker(tracker_id: str, request: Request) -> dict[str, str]:
    if not service.delete_tracker(request.app.state.settings.db_path, tracker_id):
        raise HTTPException(status_code=404, detail="Tracker not found")
    return {"status": "deleted"}


@router.get("/entries")
def list_entries(
    request: Request,
    tracker_id: str | None = None,
    tag: str | None = None,
    date: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    return service.list_entries(
        request.app.state.settings.db_path,
        request.app.state.crypto,
        tracker_id=tracker_id,
        tag=tag,
        entry_date=date,
        q=q,
    )


@router.post("/entries", status_code=201)
def create_entry(payload: WeirdEntryCreate, request: Request) -> dict[str, Any]:
    return service.create_entry(
        request.app.state.settings.db_path,
        request.app.state.crypto,
        payload.model_dump(),
    )


@router.delete("/entries/{entry_id}")
def delete_entry(entry_id: str, request: Request) -> dict[str, str]:
    if not service.delete_entry(request.app.state.settings.db_path, entry_id):
        raise HTTPException(status_code=404, detail="Entry not found")
    return {"status": "deleted"}
