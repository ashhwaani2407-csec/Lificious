"""Profile, consistency settings, and encrypted backup/restore routes."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.snapshots import get_rolling_consistency, refresh_snapshot
from app.database import get_conn, utc_now_iso, uuid7
from app.modules.fitness.calculator import compute_nutrition_targets

router = APIRouter(prefix="/api", tags=["foundation"])


def _hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2_sha256${salt.hex()}${digest.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    parts = stored.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    expected = _hash_password(password, parts[1])
    return hmac.compare_digest(expected, stored)


def _issue_session(conn: Any, user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    now = utc_now_iso()
    exp = (datetime.now(timezone.utc) + timedelta(days=30)).replace(microsecond=0).isoformat()
    conn.execute(
        "INSERT INTO auth_sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (token, user_id, now, exp),
    )
    return token


class AuthRegisterRequest(BaseModel):
    username: str = Field(min_length=2, max_length=60)
    email: str = ""
    password: str = Field(min_length=4, max_length=120)


class AuthLoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=120)


class AuthLockRequest(BaseModel):
    enabled: bool


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=120)
    new_password: str = Field(min_length=6, max_length=120)
    revoke_other_sessions: bool = True


class AccountUpdateRequest(BaseModel):
    email: str = Field(max_length=160)


class ProfileUpdate(BaseModel):
    display_name: str | None = None
    age: int | None = Field(default=None, ge=10, le=120)
    sex: str | None = None
    height_cm: float | None = Field(default=None, ge=80, le=260)
    weight_kg: float | None = Field(default=None, ge=25, le=350)
    activity_level: str | None = None
    fitness_goal: str | None = None
    target_delta_kcal: int | None = Field(default=None, ge=-1500, le=1500)
    currency: str | None = None
    tax_country: str | None = None
    fiscal_year_start_month: int | None = Field(default=None, ge=1, le=12)
    consistency_targets: dict[str, Any] | None = None
    bot_secret: str | None = None
    avatar_data: str | None = None
    bio: str | None = Field(default=None, max_length=300)
    occupation: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=120)
    target_weight_kg: float | None = Field(default=None, ge=25, le=350)
    daily_water_liters: float | None = Field(default=None, ge=0.5, le=15)
    sleep_target_hours: float | None = Field(default=None, ge=3, le=14)
    daily_steps_goal: int | None = Field(default=None, ge=500, le=50000)
    risk_profile: str | None = None
    monthly_income: float | None = Field(default=None, ge=0)
    cash_balance: float | None = Field(default=None, ge=0)
    expense_limit: float | None = Field(default=None, ge=0)
    savings_target: float | None = Field(default=None, ge=0)
    investment_target: float | None = Field(default=None, ge=0)


class BackupExportRequest(BaseModel):
    passphrase: str | None = None


class BackupRestoreRequest(BaseModel):
    bundle: dict[str, Any]
    passphrase: str | None = None


def _serialize_profile(row: dict[str, Any]) -> dict[str, Any]:
    data = dict(row)
    data["consistency_targets"] = json.loads(data.pop("consistency_targets_json") or "{}")
    data["nutrition_targets"] = compute_nutrition_targets(data)
    h_m = float(data.get("height_cm") or 175.0) / 100.0
    w_kg = float(data.get("weight_kg") or 72.0)
    bmi = round(w_kg / (h_m * h_m), 1) if h_m > 0 else 0.0
    data["bmi"] = bmi
    data["bmi_category"] = (
        "Underweight" if bmi < 18.5 else ("Healthy" if bmi < 25.0 else ("Overweight" if bmi < 30.0 else "Obese"))
    )
    return data


@router.get("/health")
def health(request: Request) -> dict[str, str]:
    """Simple liveness endpoint."""
    return {"status": "ok", "db": str(request.app.state.settings.db_path.name)}


def _extract_token(authorization: str | None) -> str | None:
    if authorization and authorization.startswith("Bearer "):
        return authorization[7:].strip() or None
    return None


def _get_current_session(conn: Any, token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    now = utc_now_iso()
    conn.execute("DELETE FROM auth_sessions WHERE expires_at <= ?", (now,))
    row = conn.execute(
        """
        SELECT s.token, s.created_at AS session_created_at, s.expires_at,
               u.id, u.username, u.email, u.created_at AS user_created_at
        FROM auth_sessions s
        JOIN auth_users u ON u.id = s.user_id
        WHERE s.token = ? AND s.expires_at > ?
        """,
        (token, now),
    ).fetchone()
    return dict(row) if row else None


@router.get("/auth/status")
def auth_status(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Return current auth lock state, whether users exist, and active logged-in user if any."""
    db_path = request.app.state.settings.db_path
    token = _extract_token(authorization)
    with get_conn(db_path) as conn:
        user_count = int(conn.execute("SELECT COUNT(*) FROM auth_users").fetchone()[0])
        prof = conn.execute("SELECT auth_lock_enabled FROM user_profile WHERE id = 'default'").fetchone()
        lock_enabled = bool(prof["auth_lock_enabled"]) if prof else False
        current_user = None
        session_expires_at = None
        active_sessions = 0
        sess = _get_current_session(conn, token)
        if sess:
            current_user = {
                "id": sess["id"],
                "username": sess["username"],
                "email": sess["email"],
                "created_at": sess["user_created_at"],
            }
            session_expires_at = sess["expires_at"]
            active_sessions = int(
                conn.execute(
                    "SELECT COUNT(*) FROM auth_sessions WHERE user_id = ? AND expires_at > ?",
                    (sess["id"], utc_now_iso()),
                ).fetchone()[0]
            )
    return {
        "has_accounts": user_count > 0,
        "lock_enabled": lock_enabled,
        "authenticated": current_user is not None,
        "user": current_user,
        "session_expires_at": session_expires_at,
        "active_sessions": active_sessions,
    }


@router.post("/auth/register", status_code=201)
def auth_register(payload: AuthRegisterRequest, request: Request) -> dict[str, Any]:
    """Register a user account inside Profile and return a session token."""
    db_path = request.app.state.settings.db_path
    uname = payload.username.strip()
    clean_email = payload.email.strip()
    if len(uname) < 2 or " " in uname:
        raise HTTPException(status_code=400, detail="Username must be at least 2 characters with no spaces")
    if len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    now = utc_now_iso()
    uid = uuid7()
    pw_hash = _hash_password(payload.password)

    with get_conn(db_path) as conn:
        existing = conn.execute("SELECT id FROM auth_users WHERE LOWER(username) = LOWER(?)", (uname,)).fetchone()
        if existing:
            raise HTTPException(status_code=400, detail="Username already exists")
        if clean_email:
            em_existing = conn.execute(
                "SELECT id FROM auth_users WHERE LOWER(email) = LOWER(?)", (clean_email,)
            ).fetchone()
            if em_existing:
                raise HTTPException(status_code=400, detail="Email already registered")
        conn.execute(
            "INSERT INTO auth_users (id, username, email, password_hash, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (uid, uname, clean_email, pw_hash, now, now),
        )
        token = _issue_session(conn, uid)
    return {"token": token, "user": {"id": uid, "username": uname, "email": clean_email, "created_at": now}}


@router.post("/auth/login")
def auth_login(payload: AuthLoginRequest, request: Request) -> dict[str, Any]:
    """Verify username or email credentials and issue a session token."""
    db_path = request.app.state.settings.db_path
    ident = payload.username.strip()
    with get_conn(db_path) as conn:
        user = conn.execute(
            """
            SELECT * FROM auth_users
            WHERE LOWER(username) = LOWER(?)
               OR (email != '' AND LOWER(email) = LOWER(?))
            """,
            (ident, ident),
        ).fetchone()
        if not user or not _verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid username/email or password")
        token = _issue_session(conn, user["id"])
    return {
        "token": token,
        "user": {
            "id": user["id"],
            "username": user["username"],
            "email": user["email"],
            "created_at": user["created_at"],
        },
    }


@router.post("/auth/logout")
def auth_logout(request: Request, authorization: str | None = Header(default=None)) -> dict[str, str]:
    """Revoke the active Bearer token."""
    db_path = request.app.state.settings.db_path
    token = _extract_token(authorization)
    if token:
        with get_conn(db_path) as conn:
            conn.execute("DELETE FROM auth_sessions WHERE token = ?", (token,))
    return {"status": "logged_out"}


@router.post("/auth/change-password")
def auth_change_password(
    payload: ChangePasswordRequest,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Verify current password, set a new salted hash, and optionally revoke other sessions."""
    db_path = request.app.state.settings.db_path
    token = _extract_token(authorization)
    with get_conn(db_path) as conn:
        sess = _get_current_session(conn, token)
        if not sess:
            raise HTTPException(status_code=401, detail="Authentication required")
        user = conn.execute("SELECT * FROM auth_users WHERE id = ?", (sess["id"],)).fetchone()
        if not user or not _verify_password(payload.current_password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Current password is incorrect")
        new_hash = _hash_password(payload.new_password)
        now = utc_now_iso()
        conn.execute(
            "UPDATE auth_users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (new_hash, now, sess["id"]),
        )
        revoked = 0
        if payload.revoke_other_sessions and token:
            cur = conn.execute(
                "DELETE FROM auth_sessions WHERE user_id = ? AND token != ?",
                (sess["id"], token),
            )
            revoked = cur.rowcount
    return {"status": "password_updated", "revoked_other_sessions": revoked}


@router.patch("/auth/account")
def auth_update_account(
    payload: AccountUpdateRequest,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Update account email for the active signed-in user."""
    db_path = request.app.state.settings.db_path
    token = _extract_token(authorization)
    clean_email = payload.email.strip()
    with get_conn(db_path) as conn:
        sess = _get_current_session(conn, token)
        if not sess:
            raise HTTPException(status_code=401, detail="Authentication required")
        if clean_email:
            clash = conn.execute(
                "SELECT id FROM auth_users WHERE LOWER(email) = LOWER(?) AND id != ?",
                (clean_email, sess["id"]),
            ).fetchone()
            if clash:
                raise HTTPException(status_code=400, detail="Email already in use by another account")
        conn.execute(
            "UPDATE auth_users SET email = ?, updated_at = ? WHERE id = ?",
            (clean_email, utc_now_iso(), sess["id"]),
        )
    return {"email": clean_email}


@router.get("/auth/sessions")
def auth_list_sessions(
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """List non-expired sessions for the authenticated user without exposing secrets."""
    db_path = request.app.state.settings.db_path
    token = _extract_token(authorization)
    with get_conn(db_path) as conn:
        sess = _get_current_session(conn, token)
        if not sess:
            raise HTTPException(status_code=401, detail="Authentication required")
        rows = conn.execute(
            """
            SELECT token, created_at, expires_at
            FROM auth_sessions
            WHERE user_id = ? AND expires_at > ?
            ORDER BY created_at DESC
            """,
            (sess["id"], utc_now_iso()),
        ).fetchall()
    return {
        "sessions": [
            {
                "id_prefix": r["token"][:8],
                "created_at": r["created_at"],
                "expires_at": r["expires_at"],
                "is_current": r["token"] == token,
            }
            for r in rows
        ]
    }


@router.delete("/auth/sessions")
def auth_revoke_other_sessions(
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Sign out all other active sessions while keeping the current session."""
    db_path = request.app.state.settings.db_path
    token = _extract_token(authorization)
    with get_conn(db_path) as conn:
        sess = _get_current_session(conn, token)
        if not sess:
            raise HTTPException(status_code=401, detail="Authentication required")
        cur = conn.execute(
            "DELETE FROM auth_sessions WHERE user_id = ? AND token != ?",
            (sess["id"], token),
        )
    return {"revoked": cur.rowcount}


@router.post("/auth/lock")
def auth_toggle_lock(payload: AuthLockRequest, request: Request) -> dict[str, Any]:
    """Enable or disable requiring login across the app."""
    db_path = request.app.state.settings.db_path
    with get_conn(db_path) as conn:
        user_count = int(conn.execute("SELECT COUNT(*) FROM auth_users").fetchone()[0])
        if payload.enabled and user_count == 0:
            raise HTTPException(status_code=400, detail="Create an account first before enabling login lock.")
        conn.execute(
            "UPDATE user_profile SET auth_lock_enabled = ?, updated_at = ? WHERE id = 'default'",
            (1 if payload.enabled else 0, utc_now_iso()),
        )
    return {"lock_enabled": payload.enabled}


@router.get("/profile")
def get_profile(request: Request) -> dict[str, Any]:
    """Fetch the single-user profile and derived nutrition targets."""
    db_path = request.app.state.settings.db_path
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM user_profile WHERE id = 'default'").fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Profile not initialized")
        return _serialize_profile(dict(row))


@router.put("/profile")
def update_profile(payload: ProfileUpdate, request: Request) -> dict[str, Any]:
    """Update profile settings and recompute today's snapshot."""
    db_path = request.app.state.settings.db_path
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        return get_profile(request)

    if "consistency_targets" in updates:
        updates["consistency_targets_json"] = json.dumps(updates.pop("consistency_targets"))

    updates["updated_at"] = utc_now_iso()
    set_clause = ", ".join(f"{k} = ?" for k in updates)

    with get_conn(db_path) as conn:
        conn.execute(
            f"UPDATE user_profile SET {set_clause} WHERE id = 'default'",
            list(updates.values()),
        )
        row = conn.execute("SELECT * FROM user_profile WHERE id = 'default'").fetchone()
        result = _serialize_profile(dict(row))

    refresh_snapshot(db_path)
    return result


@router.get("/consistency")
def read_consistency(request: Request, days: int = 30) -> dict[str, Any]:
    """Return rolling consistency % across the requested window."""
    if days < 1 or days > 365:
        raise HTTPException(status_code=400, detail="days must be between 1 and 365")
    return get_rolling_consistency(request.app.state.settings.db_path, days=days)


@router.post("/backup/export")
def export_backup(payload: BackupExportRequest, request: Request) -> dict[str, Any]:
    """Export all tables as plain JSON or passphrase-encrypted AES-GCM bundle."""
    try:
        return request.app.state.backup.export_bundle(payload.passphrase)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/backup/restore")
def restore_backup(payload: BackupRestoreRequest, request: Request) -> dict[str, Any]:
    """Restore an exported plain or encrypted backup bundle."""
    try:
        counts = request.app.state.backup.restore_bundle(payload.bundle, payload.passphrase)
        refresh_snapshot(request.app.state.settings.db_path)
        return {"status": "restored", "counts": counts}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Restore failed: {exc}") from exc
