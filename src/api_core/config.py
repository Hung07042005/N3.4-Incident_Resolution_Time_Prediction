"""Environment-driven configuration for the FastAPI service."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from src import db_manager


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class ApiSettings:
    """Runtime settings resolved from environment variables and repo defaults."""

    db_path: Path
    strict_categories: bool = True
    auto_init_db: bool = True

    @classmethod
    def from_env(cls) -> "ApiSettings":
        raw_db = os.environ.get("N34_DB_PATH")
        db_path = Path(raw_db).expanduser() if raw_db else db_manager.DEFAULT_DB_PATH
        return cls(
            db_path=db_path,
            strict_categories=_env_bool("N34_STRICT_CATEGORIES", True),
            auto_init_db=_env_bool("N34_AUTO_INIT_DB", True),
        )
