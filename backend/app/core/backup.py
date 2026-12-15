"""Full database JSON backup/restore (plain or passphrase-encrypted)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.core.crypto import CryptoService
from app.database import get_conn, utc_now_iso

# Ordered parent-before-child so foreign key checks pass during restore.
BACKUP_TABLES = [
    "user_profile",
    "tax_rules",
    "weird_trackers",
    "weird_entries",
    "tasks",
    "food_presets",
    "fitness_logs",
    "assets",
    "investment_transactions",
    "daily_snapshots",
    "weekly_reviews",
    "holidays",
    "expense_categories",
    "expenses",
    "loans",
    "wishlist_items",
    "stock_watchlists",
    "stock_watchlist_items",
    "stock_alerts",
]


class BackupService:
    """Exports and idempotently restores full user data."""

    def __init__(self, db_path: Path, crypto: CryptoService) -> None:
        self.db_path = db_path
        self.crypto = crypto

    def export_plain(self) -> dict[str, Any]:
        """Export all tables as structured JSON, decrypting local field tokens for portability."""
        tables: dict[str, list[dict[str, Any]]] = {}
        with get_conn(self.db_path) as conn:
            for table in BACKUP_TABLES:
                rows = [dict(r) for r in conn.execute(f"SELECT * FROM {table}").fetchall()]
                if table == "weird_entries":
                    for row in rows:
                        if row.get("is_encrypted"):
                            row["payload_raw"] = self.crypto.decrypt_text(row["payload_raw"])
                            row["is_encrypted"] = 0
                            row["_reencrypt_on_restore"] = 1
                tables[table] = rows
        return {
            "schema_version": 1,
            "exported_at": utc_now_iso(),
            "tables": tables,
        }

    def export_bundle(self, passphrase: str | None = None) -> dict[str, Any]:
        """Export plain JSON or passphrase-encrypted envelope."""
        plain = self.export_plain()
        if not passphrase:
            return plain
        return CryptoService.encrypt_with_passphrase(json.dumps(plain), passphrase)

    def restore_bundle(self, payload: dict[str, Any], passphrase: str | None = None) -> dict[str, int]:
        """Restore a plain or passphrase-encrypted backup bundle via upsert."""
        if payload.get("format") == "lifeos-encrypted-backup-v1":
            if not passphrase:
                raise ValueError("Passphrase is required to decrypt this backup.")
            decrypted_str = CryptoService.decrypt_with_passphrase(payload, passphrase)
            data = json.loads(decrypted_str)
        else:
            data = payload

        if data.get("schema_version") != 1 or "tables" not in data:
            raise ValueError("Invalid backup payload structure.")

        tables_data = data["tables"]
        counts: dict[str, int] = {}

        with get_conn(self.db_path) as conn:
            for table in BACKUP_TABLES:
                rows = tables_data.get(table, [])
                if not rows:
                    counts[table] = 0
                    continue
                valid_cols = {
                    r["name"]
                    for r in conn.execute(f"PRAGMA table_info({table})").fetchall()
                }
                restored = 0
                for raw_row in rows:
                    row = dict(raw_row)
                    if table == "weird_entries" and row.pop("_reencrypt_on_restore", 0):
                        row["payload_raw"] = self.crypto.encrypt_text(row["payload_raw"])
                        row["is_encrypted"] = 1

                    cols = [c for c in row.keys() if c in valid_cols]
                    if "id" not in cols:
                        continue
                    placeholders = ", ".join(["?"] * len(cols))
                    col_list = ", ".join(cols)
                    update_clause = ", ".join(f"{c} = excluded.{c}" for c in cols if c != "id")
                    sql = f"""
                        INSERT INTO {table} ({col_list}) VALUES ({placeholders})
                        ON CONFLICT(id) DO UPDATE SET {update_clause}
                    """
                    conn.execute(sql, [row[c] for c in cols])
                    restored += 1
                counts[table] = restored
        return counts
