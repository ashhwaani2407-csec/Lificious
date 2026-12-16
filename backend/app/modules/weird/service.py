"""Weird section service: dynamic custom trackers, JSONB payloads, optional encryption."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.core.crypto import CryptoService
from app.core.snapshots import refresh_snapshot
from app.database import get_conn, local_today_iso, utc_now_iso, uuid7


def _serialize_tracker(row: Any) -> dict[str, Any]:
    d = dict(row)
    d["fields_schema"] = json.loads(d.pop("fields_schema_json") or "[]")
    d["encrypt_entries"] = bool(d["encrypt_entries"])
    d["pinned"] = bool(d["pinned"])
    return d


def _serialize_entry(row: Any, crypto: CryptoService) -> dict[str, Any]:
    d = dict(row)
    raw = d.pop("payload_raw")
    is_enc = bool(d["is_encrypted"])
    if is_enc:
        raw = crypto.decrypt_text(raw)
    try:
        d["payload"] = json.loads(raw)
    except json.JSONDecodeError:
        d["payload"] = {"raw": raw}
    d["is_encrypted"] = is_enc
    d["tags"] = json.loads(d.pop("tags_json") or "[]")
    return d


def list_trackers(db_path: Path) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM weird_trackers WHERE deleted_at IS NULL ORDER BY pinned DESC, created_at ASC"
        ).fetchall()
    return [_serialize_tracker(r) for r in rows]


def create_tracker(db_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    tid = uuid7()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO weird_trackers (
                id, name, description, icon, fields_schema_json, encrypt_entries, pinned,
                created_at, updated_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                tid,
                data["name"].strip(),
                data.get("description", ""),
                data.get("icon", "~"),
                json.dumps(data.get("fields_schema") or []),
                1 if data.get("encrypt_entries") else 0,
                1 if data.get("pinned", True) else 0,
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM weird_trackers WHERE id = ?", (tid,)).fetchone()
    return _serialize_tracker(row)


def delete_tracker(db_path: Path, tracker_id: str) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE weird_trackers SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (now, now, tracker_id),
        )
        return cur.rowcount > 0


def create_entry(db_path: Path, crypto: CryptoService, data: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    eid = uuid7()
    tracker_id = data.get("tracker_id")
    entry_date = data.get("entry_date") or local_today_iso()
    encrypt_flag = data.get("encrypt")

    with get_conn(db_path) as conn:
        if tracker_id and encrypt_flag is None:
            tr = conn.execute(
                "SELECT encrypt_entries FROM weird_trackers WHERE id = ? AND deleted_at IS NULL",
                (tracker_id,),
            ).fetchone()
            if tr:
                encrypt_flag = bool(tr["encrypt_entries"])
        should_encrypt = bool(encrypt_flag)

        payload_str = json.dumps(data.get("payload") or {})
        stored_raw = crypto.encrypt_text(payload_str) if should_encrypt else payload_str
        clean_tags = sorted({t.strip().lower() for t in (data.get("tags") or []) if t.strip()})

        conn.execute(
            """
            INSERT INTO weird_entries (
                id, tracker_id, entry_date, title, payload_raw, is_encrypted,
                tags_json, created_at, updated_at, deleted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                eid,
                tracker_id,
                entry_date,
                data.get("title", "").strip(),
                stored_raw,
                1 if should_encrypt else 0,
                json.dumps(clean_tags),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM weird_entries WHERE id = ?", (eid,)).fetchone()
        created = _serialize_entry(row, crypto)

    refresh_snapshot(db_path, entry_date)
    return created


def list_entries(
    db_path: Path,
    crypto: CryptoService,
    tracker_id: str | None = None,
    tag: str | None = None,
    entry_date: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    clauses = ["deleted_at IS NULL"]
    params: list[Any] = []
    if tracker_id:
        clauses.append("tracker_id = ?")
        params.append(tracker_id)
    if entry_date:
        clauses.append("entry_date = ?")
        params.append(entry_date)

    where = " AND ".join(clauses)
    with get_conn(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM weird_entries WHERE {where} ORDER BY entry_date DESC, created_at DESC",
            params,
        ).fetchall()

    items = [_serialize_entry(r, crypto) for r in rows]
    if tag:
        needle_tag = tag.strip().lower()
        items = [i for i in items if needle_tag in i["tags"]]
    if q:
        needle_q = q.strip().lower()
        items = [
            i for i in items
            if needle_q in i["title"].lower()
            or needle_q in json.dumps(i["payload"]).lower()
            or any(needle_q in t for t in i["tags"])
        ]
    return items


def delete_entry(db_path: Path, entry_id: str) -> bool:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT entry_date FROM weird_entries WHERE id = ? AND deleted_at IS NULL", (entry_id,)).fetchone()
        if not row:
            return False
        conn.execute(
            "UPDATE weird_entries SET deleted_at = ?, updated_at = ? WHERE id = ?",
            (now, now, entry_id),
        )
        entry_date = row["entry_date"]
    refresh_snapshot(db_path, entry_date)
    return True
