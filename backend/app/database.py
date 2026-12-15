"""SQLite database helpers, UUIDv7 generator, and sync-safe schema bootstrap."""

from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterator

DEFAULT_TAX_RULES = {
    "IN": {
        "fiscal_year_start_month": 4,
        "notes": "Configurable India preset (informational tracking only; verify current slabs).",
        "categories": {
            "equity": {"ltcg_holding_days": 366, "stcg_rate": 0.20, "ltcg_rate": 0.125, "ltcg_exemption": 125000.0},
            "mutual_fund": {"ltcg_holding_days": 366, "stcg_rate": 0.20, "ltcg_rate": 0.125, "ltcg_exemption": 125000.0},
            "commodity": {"ltcg_holding_days": 731, "stcg_rate": 0.30, "ltcg_rate": 0.125, "ltcg_exemption": 0.0},
            "fd": {"ltcg_holding_days": 99999, "stcg_rate": 0.30, "ltcg_rate": 0.30, "ltcg_exemption": 0.0},
            "debt": {"ltcg_holding_days": 731, "stcg_rate": 0.30, "ltcg_rate": 0.30, "ltcg_exemption": 0.0},
            "crypto": {"ltcg_holding_days": 99999, "stcg_rate": 0.30, "ltcg_rate": 0.30, "ltcg_exemption": 0.0, "no_loss_offset": True},
            "real_estate": {"ltcg_holding_days": 731, "stcg_rate": 0.30, "ltcg_rate": 0.125, "ltcg_exemption": 0.0},
            "other": {"ltcg_holding_days": 1096, "stcg_rate": 0.30, "ltcg_rate": 0.20, "ltcg_exemption": 0.0},
        },
        "dividend_rate": 0.30,
    },
    "US": {
        "fiscal_year_start_month": 1,
        "notes": "Configurable US preset (informational tracking only; verify current brackets).",
        "categories": {
            "equity": {"ltcg_holding_days": 366, "stcg_rate": 0.24, "ltcg_rate": 0.15, "ltcg_exemption": 0.0},
            "mutual_fund": {"ltcg_holding_days": 366, "stcg_rate": 0.24, "ltcg_rate": 0.15, "ltcg_exemption": 0.0},
            "commodity": {"ltcg_holding_days": 366, "stcg_rate": 0.24, "ltcg_rate": 0.20, "ltcg_exemption": 0.0},
            "fd": {"ltcg_holding_days": 99999, "stcg_rate": 0.24, "ltcg_rate": 0.24, "ltcg_exemption": 0.0},
            "debt": {"ltcg_holding_days": 366, "stcg_rate": 0.24, "ltcg_rate": 0.15, "ltcg_exemption": 0.0},
            "crypto": {"ltcg_holding_days": 366, "stcg_rate": 0.24, "ltcg_rate": 0.15, "ltcg_exemption": 0.0},
            "real_estate": {"ltcg_holding_days": 366, "stcg_rate": 0.24, "ltcg_rate": 0.15, "ltcg_exemption": 0.0},
            "other": {"ltcg_holding_days": 366, "stcg_rate": 0.24, "ltcg_rate": 0.15, "ltcg_exemption": 0.0},
        },
        "dividend_rate": 0.15,
    },
}


def uuid7() -> str:
    """Generate an RFC-9562 time-sortable UUIDv7 string."""
    ts_ms = time.time_ns() // 1_000_000
    rand = os.urandom(10)
    b = bytearray(16)
    b[0:6] = ts_ms.to_bytes(6, "big")
    b[6] = 0x70 | (rand[0] & 0x0F)
    b[7] = rand[1]
    b[8] = 0x80 | (rand[2] & 0x3F)
    b[9:16] = rand[3:10]
    h = b.hex()
    return f"{h[0:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def local_today_iso() -> str:
    """Return current local calendar date as YYYY-MM-DD."""
    return date.today().isoformat()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user_profile (
    id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL DEFAULT 'Personal',
    age INTEGER NOT NULL DEFAULT 28,
    sex TEXT NOT NULL DEFAULT 'male',
    height_cm REAL NOT NULL DEFAULT 175.0,
    weight_kg REAL NOT NULL DEFAULT 72.0,
    activity_level TEXT NOT NULL DEFAULT 'moderate',
    fitness_goal TEXT NOT NULL DEFAULT 'maintain',
    target_delta_kcal INTEGER NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'INR',
    tax_country TEXT NOT NULL DEFAULT 'IN',
    fiscal_year_start_month INTEGER NOT NULL DEFAULT 4,
    consistency_targets_json TEXT NOT NULL DEFAULT '{"calorie_tolerance_pct": 15, "min_task_pct": 70}',
    bot_secret TEXT NOT NULL DEFAULT '',
    avatar_data TEXT NOT NULL DEFAULT '',
    bio TEXT NOT NULL DEFAULT '',
    occupation TEXT NOT NULL DEFAULT '',
    city TEXT NOT NULL DEFAULT '',
    target_weight_kg REAL,
    daily_water_liters REAL NOT NULL DEFAULT 3.0,
    sleep_target_hours REAL NOT NULL DEFAULT 7.5,
    daily_steps_goal INTEGER NOT NULL DEFAULT 8000,
    risk_profile TEXT NOT NULL DEFAULT 'moderate',
    monthly_income REAL NOT NULL DEFAULT 0.0,
    cash_balance REAL NOT NULL DEFAULT 0.0,
    expense_limit REAL NOT NULL DEFAULT 0.0,
    savings_target REAL NOT NULL DEFAULT 0.0,
    investment_target REAL NOT NULL DEFAULT 0.0,
    auth_lock_enabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    priority TEXT NOT NULL DEFAULT 'medium',
    due_date TEXT,
    start_at TEXT,
    end_at TEXT,
    is_event INTEGER NOT NULL DEFAULT 0,
    recurrence_rule TEXT,
    tags_json TEXT NOT NULL DEFAULT '[]',
    billable INTEGER NOT NULL DEFAULT 0,
    completed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(due_date, status, deleted_at);

CREATE TABLE IF NOT EXISTS weird_trackers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    icon TEXT NOT NULL DEFAULT '*',
    fields_schema_json TEXT NOT NULL DEFAULT '[]',
    encrypt_entries INTEGER NOT NULL DEFAULT 0,
    pinned INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS weird_entries (
    id TEXT PRIMARY KEY,
    tracker_id TEXT,
    entry_date TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    payload_raw TEXT NOT NULL,
    is_encrypted INTEGER NOT NULL DEFAULT 0,
    tags_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    FOREIGN KEY (tracker_id) REFERENCES weird_trackers(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_weird_entries_date ON weird_entries(entry_date, deleted_at);

CREATE TABLE IF NOT EXISTS food_presets (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    calories REAL NOT NULL,
    protein_g REAL NOT NULL DEFAULT 0,
    carbs_g REAL NOT NULL DEFAULT 0,
    fat_g REAL NOT NULL DEFAULT 0,
    serving_label TEXT NOT NULL DEFAULT '1 serving',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS fitness_logs (
    id TEXT PRIMARY KEY,
    log_date TEXT NOT NULL,
    log_type TEXT NOT NULL,
    name TEXT NOT NULL,
    calories REAL NOT NULL,
    protein_g REAL NOT NULL DEFAULT 0,
    carbs_g REAL NOT NULL DEFAULT 0,
    fat_g REAL NOT NULL DEFAULT 0,
    duration_min REAL NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_fitness_logs_date ON fitness_logs(log_date, log_type, deleted_at);

CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    tax_category TEXT NOT NULL DEFAULT 'equity',
    currency TEXT NOT NULL DEFAULT 'INR',
    manual_price REAL,
    last_price REAL,
    last_price_at TEXT,
    fd_interest_rate REAL,
    fd_tenure_months INTEGER,
    fd_compounding TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS investment_transactions (
    id TEXT PRIMARY KEY,
    asset_id TEXT NOT NULL,
    tx_type TEXT NOT NULL,
    quantity REAL NOT NULL,
    unit_price REAL NOT NULL,
    fees REAL NOT NULL DEFAULT 0,
    tds_withheld REAL NOT NULL DEFAULT 0,
    tx_date TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    FOREIGN KEY (asset_id) REFERENCES assets(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_inv_tx_asset_date ON investment_transactions(asset_id, tx_date, deleted_at);

CREATE TABLE IF NOT EXISTS tax_rules (
    id TEXT PRIMARY KEY,
    country_code TEXT NOT NULL UNIQUE,
    fiscal_year_start_month INTEGER NOT NULL,
    rules_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS daily_snapshots (
    id TEXT PRIMARY KEY,
    snapshot_date TEXT NOT NULL UNIQUE,
    tasks_due INTEGER NOT NULL DEFAULT 0,
    tasks_done INTEGER NOT NULL DEFAULT 0,
    events_count INTEGER NOT NULL DEFAULT 0,
    calories_required REAL NOT NULL DEFAULT 0,
    calories_in REAL NOT NULL DEFAULT 0,
    calories_burned REAL NOT NULL DEFAULT 0,
    net_calories REAL NOT NULL DEFAULT 0,
    fitness_on_target INTEGER NOT NULL DEFAULT 0,
    planner_on_target INTEGER NOT NULL DEFAULT 0,
    weird_count INTEGER NOT NULL DEFAULT 0,
    weird_tags_json TEXT NOT NULL DEFAULT '[]',
    portfolio_value REAL NOT NULL DEFAULT 0,
    expenses_today REAL NOT NULL DEFAULT 0,
    net_worth REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_snapshots_date ON daily_snapshots(snapshot_date, deleted_at);

CREATE TABLE IF NOT EXISTS weekly_reviews (
    id TEXT PRIMARY KEY,
    week_start TEXT NOT NULL,
    week_end TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    reflection_notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS holidays (
    id TEXT PRIMARY KEY,
    holiday_date TEXT NOT NULL,
    name TEXT NOT NULL,
    holiday_type TEXT NOT NULL DEFAULT 'personal',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_holidays_date ON holidays(holiday_date, deleted_at);

CREATE TABLE IF NOT EXISTS expense_categories (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    color TEXT NOT NULL DEFAULT '#6366f1',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS expenses (
    id TEXT PRIMARY KEY,
    spend_date TEXT NOT NULL,
    amount REAL NOT NULL,
    category TEXT NOT NULL,
    tags_json TEXT NOT NULL DEFAULT '[]',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(spend_date, category, deleted_at);

CREATE TABLE IF NOT EXISTS loans (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    lender TEXT NOT NULL DEFAULT '',
    principal_amount REAL NOT NULL DEFAULT 0,
    outstanding_amount REAL NOT NULL DEFAULT 0,
    interest_rate REAL NOT NULL DEFAULT 0,
    emi_amount REAL NOT NULL DEFAULT 0,
    due_date TEXT,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS auth_users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    token TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES auth_users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS wishlist_items (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'purchase',
    priority TEXT NOT NULL DEFAULT 'medium',
    status TEXT NOT NULL DEFAULT 'active',
    estimated_cost REAL NOT NULL DEFAULT 0,
    saved_amount REAL NOT NULL DEFAULT 0,
    symbol TEXT NOT NULL DEFAULT '',
    target_buy_price REAL,
    current_market_price REAL,
    last_price_at TEXT,
    target_date TEXT,
    url TEXT NOT NULL DEFAULT '',
    tags_json TEXT NOT NULL DEFAULT '[]',
    notes TEXT NOT NULL DEFAULT '',
    cooling_off_days INTEGER NOT NULL DEFAULT 3,
    fulfilled_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_wishlist_status ON wishlist_items(category, status, deleted_at);

CREATE TABLE IF NOT EXISTS stock_watchlists (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    color TEXT NOT NULL DEFAULT '#10b981',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS stock_watchlist_items (
    id TEXT PRIMARY KEY,
    watchlist_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    company_name TEXT NOT NULL DEFAULT '',
    current_price REAL,
    last_price_at TEXT,
    target_buy_price REAL,
    notes TEXT NOT NULL DEFAULT '',
    tags_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    FOREIGN KEY (watchlist_id) REFERENCES stock_watchlists(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_sw_items_watchlist ON stock_watchlist_items(watchlist_id, deleted_at);

CREATE TABLE IF NOT EXISTS stock_alerts (
    id TEXT PRIMARY KEY,
    stock_item_id TEXT NOT NULL,
    condition TEXT NOT NULL DEFAULT 'below',
    target_price REAL NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    triggered_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    FOREIGN KEY (stock_item_id) REFERENCES stock_watchlist_items(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_stock_alerts_item ON stock_alerts(stock_item_id, is_active, deleted_at);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    """Open a configured SQLite connection with row dictionary access."""
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def get_conn(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Context manager yielding a committed/rolled-back SQLite connection."""
    conn = connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db(db_path: Path, default_bot_secret: str = "personal-bot-dev-secret") -> None:
    """Initialize tables and seed default profile, tax rules, and starter weird tracker."""
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.executescript(SCHEMA_SQL)

        # Safe additive migrations for existing local SQLite databases
        for col, col_def in [
            ("avatar_data", "TEXT NOT NULL DEFAULT ''"),
            ("bio", "TEXT NOT NULL DEFAULT ''"),
            ("occupation", "TEXT NOT NULL DEFAULT ''"),
            ("city", "TEXT NOT NULL DEFAULT ''"),
            ("target_weight_kg", "REAL"),
            ("daily_water_liters", "REAL NOT NULL DEFAULT 3.0"),
            ("sleep_target_hours", "REAL NOT NULL DEFAULT 7.5"),
            ("daily_steps_goal", "INTEGER NOT NULL DEFAULT 8000"),
            ("risk_profile", "TEXT NOT NULL DEFAULT 'moderate'"),
            ("monthly_income", "REAL NOT NULL DEFAULT 0.0"),
            ("cash_balance", "REAL NOT NULL DEFAULT 0.0"),
            ("expense_limit", "REAL NOT NULL DEFAULT 0.0"),
            ("savings_target", "REAL NOT NULL DEFAULT 0.0"),
            ("investment_target", "REAL NOT NULL DEFAULT 0.0"),
            ("auth_lock_enabled", "INTEGER NOT NULL DEFAULT 0"),
        ]:
            _ensure_column(conn, "user_profile", col, col_def)

        for col, col_def in [
            ("expenses_today", "REAL NOT NULL DEFAULT 0"),
            ("net_worth", "REAL NOT NULL DEFAULT 0"),
        ]:
            _ensure_column(conn, "daily_snapshots", col, col_def)

        for col, col_def in [
            ("fd_interest_rate", "REAL"),
            ("fd_tenure_months", "INTEGER"),
            ("fd_compounding", "TEXT"),
        ]:
            _ensure_column(conn, "assets", col, col_def)

        # Seed default user profile once
        existing_profile = conn.execute("SELECT id FROM user_profile WHERE id = 'default'").fetchone()
        if not existing_profile:
            conn.execute(
                """
                INSERT INTO user_profile (id, bot_secret, created_at, updated_at)
                VALUES ('default', ?, ?, ?)
                """,
                (default_bot_secret, now, now),
            )

        # Seed editable tax rule presets once and ensure new categories exist in existing DBs
        for code, cfg in DEFAULT_TAX_RULES.items():
            existing_rule = conn.execute("SELECT id, rules_json FROM tax_rules WHERE country_code = ?", (code,)).fetchone()
            if not existing_rule:
                conn.execute(
                    """
                    INSERT INTO tax_rules (id, country_code, fiscal_year_start_month, rules_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (code, code, cfg["fiscal_year_start_month"], json.dumps(cfg), now, now),
                )
            else:
                stored = json.loads(existing_rule["rules_json"] or "{}")
                cats = stored.setdefault("categories", {})
                changed = False
                for cat_key, cat_val in cfg["categories"].items():
                    if cat_key not in cats:
                        cats[cat_key] = cat_val
                        changed = True
                if changed:
                    conn.execute(
                        "UPDATE tax_rules SET rules_json = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(stored), now, existing_rule["id"]),
                    )

        # Seed starter Weird tracker & common food presets only if empty
        tracker_count = conn.execute("SELECT COUNT(*) FROM weird_trackers").fetchone()[0]
        if tracker_count == 0:
            conn.execute(
                """
                INSERT INTO weird_trackers (id, name, description, icon, fields_schema_json, encrypt_entries, pinned, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 0, 1, ?, ?)
                """,
                (
                    uuid7(),
                    "Mood & Brain Dump",
                    "Quick energy rating, sleep quality, and random thoughts.",
                    "~",
                    json.dumps([
                        {"key": "mood", "label": "Mood (1-5)", "type": "rating"},
                        {"key": "sleep_hrs", "label": "Sleep Hours", "type": "number"},
                        {"key": "note", "label": "Random Thought", "type": "text"},
                    ]),
                    now,
                    now,
                ),
            )

        # Ensure at least one default stock watchlist exists and migrate any legacy wishlist stock rows
        wl_count = conn.execute(
            "SELECT COUNT(*) FROM stock_watchlists WHERE deleted_at IS NULL"
        ).fetchone()[0]
        if wl_count == 0:
            default_wl_id = uuid7()
            conn.execute(
                """
                INSERT INTO stock_watchlists (id, name, description, color, created_at, updated_at, deleted_at)
                VALUES (?, ?, ?, ?, ?, ?, NULL)
                """,
                (default_wl_id, "Core Watchlist", "Primary equities & price alert targets", "#10b981", now, now),
            )
            legacy_stocks = conn.execute(
                """
                SELECT * FROM wishlist_items
                WHERE category = 'stock' AND deleted_at IS NULL AND symbol != ''
                """
            ).fetchall()
            for ls in legacy_stocks:
                s_id = uuid7()
                conn.execute(
                    """
                    INSERT INTO stock_watchlist_items (
                        id, watchlist_id, symbol, company_name, current_price, last_price_at,
                        target_buy_price, notes, tags_json, created_at, updated_at, deleted_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                    """,
                    (
                        s_id,
                        default_wl_id,
                        ls["symbol"].strip().upper(),
                        ls["title"],
                        ls["current_market_price"],
                        ls["last_price_at"],
                        ls["target_buy_price"],
                        ls["notes"] or "",
                        ls["tags_json"] or "[]",
                        ls["created_at"],
                        now,
                    ),
                )
                if ls["target_buy_price"] is not None:
                    triggered = (
                        now
                        if (
                            ls["current_market_price"] is not None
                            and float(ls["current_market_price"]) <= float(ls["target_buy_price"])
                        )
                        else None
                    )
                    conn.execute(
                        """
                        INSERT INTO stock_alerts (
                            id, stock_item_id, condition, target_price, label,
                            is_active, triggered_at, created_at, updated_at, deleted_at
                        ) VALUES (?, ?, 'below', ?, 'Target Buy Zone', 1, ?, ?, ?, NULL)
                        """,
                        (uuid7(), s_id, float(ls["target_buy_price"]), triggered, now, now),
                    )
