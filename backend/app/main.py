"""FastAPI application factory for Personal Lifestyle OS."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import Settings
from app.core.backup import BackupService
from app.core.capture_router import router as capture_router
from app.core.crypto import CryptoService
from app.database import get_conn, init_db, utc_now_iso
from app.modules.expenses.router import router as expenses_router
from app.modules.fitness.router import router as fitness_router
from app.modules.intelligence.router import router as intelligence_router
from app.modules.investments.router import router as investments_router
from app.modules.planner.router import router as planner_router
from app.modules.profile.router import router as profile_router
from app.modules.weird.router import router as weird_router
from app.modules.wishlist.router import router as wishlist_router, stocks_router as stock_watchlists_router


def create_app(data_dir: Path | None = None, db_path: Path | None = None) -> FastAPI:
    """Create and configure a FastAPI instance with initialized SQLite storage."""
    settings = Settings.load(data_dir=data_dir, db_path=db_path)
    init_db(settings.db_path, default_bot_secret=settings.default_bot_secret)

    crypto = CryptoService(settings.master_key_path, settings.master_key_env)
    backup = BackupService(settings.db_path, crypto)

    app = FastAPI(title="Personal Lifestyle OS", version="0.1.0")
    app.state.settings = settings
    app.state.crypto = crypto
    app.state.backup = backup

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    PUBLIC_AUTH_PATHS = {"/api/health", "/api/auth/status", "/api/auth/login", "/api/auth/register", "/api/ingest/bot"}

    @app.middleware("http")
    async def enforce_optional_login_lock(request: Request, call_next):
        if request.url.path.startswith("/api/") and request.url.path not in PUBLIC_AUTH_PATHS and request.method != "OPTIONS":
            with get_conn(settings.db_path) as conn:
                prof = conn.execute("SELECT auth_lock_enabled FROM user_profile WHERE id = 'default'").fetchone()
                locked = bool(prof["auth_lock_enabled"]) if prof else False
                if locked:
                    auth_header = request.headers.get("authorization", "")
                    token = auth_header[7:].strip() if auth_header.startswith("Bearer ") else ""
                    sess = (
                        conn.execute(
                            "SELECT expires_at FROM auth_sessions WHERE token = ?",
                            (token,),
                        ).fetchone()
                        if token
                        else None
                    )
                    if not sess or sess["expires_at"] <= utc_now_iso():
                        return JSONResponse(status_code=401, content={"detail": "Authentication required. Please sign in on Profile."})
        return await call_next(request)

    app.include_router(profile_router)
    app.include_router(capture_router)
    app.include_router(planner_router)
    app.include_router(fitness_router)
    app.include_router(investments_router)
    app.include_router(expenses_router)
    app.include_router(wishlist_router)
    app.include_router(stock_watchlists_router)
    app.include_router(weird_router)
    app.include_router(intelligence_router)
    return app


app = create_app()
