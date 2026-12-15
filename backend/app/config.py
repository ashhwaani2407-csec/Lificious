"""Application configuration settings."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("LIFESTYLE_DATA_DIR", str(BASE_DIR / "data")))


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings derived from environment or defaults."""

    data_dir: Path
    db_path: Path
    master_key_path: Path
    master_key_env: str | None
    default_bot_secret: str

    @classmethod
    def load(cls, data_dir: Path | None = None, db_path: Path | None = None) -> "Settings":
        resolved_data = data_dir or DATA_DIR
        resolved_data.mkdir(parents=True, exist_ok=True)
        resolved_db = db_path or Path(os.getenv("LIFESTYLE_DB_PATH", str(resolved_data / "lifestyle.db")))
        resolved_db.parent.mkdir(parents=True, exist_ok=True)
        return cls(
            data_dir=resolved_data,
            db_path=resolved_db,
            master_key_path=resolved_data / ".master.key",
            master_key_env=os.getenv("LIFESTYLE_MASTER_KEY"),
            default_bot_secret=os.getenv("LIFESTYLE_BOT_SECRET", "personal-bot-dev-secret"),
        )
