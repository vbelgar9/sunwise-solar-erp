"""Application paths and shared Sunwise Solar UI settings.

This module contains configuration that is safe to import from any layer. It
does not open the database or create files automatically; call
``ensure_app_directories`` during application startup when the directories are
needed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


# settings.py is in <project_root>/config/settings.py.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "config"
DATABASE_DIR = PROJECT_ROOT / "database"
SCHEMA_PATH = DATABASE_DIR / "schema.sql"

# SUNWISE_DB_PATH is useful for tests, portable deployments, or a user-data
# directory while retaining the project-local database as the default.
_configured_database_path = os.getenv("SUNWISE_DB_PATH")
DATABASE_PATH = (
    Path(_configured_database_path).expanduser().resolve()
    if _configured_database_path
    else DATABASE_DIR / "inventory.db"
)

BACKUP_DIR = DATABASE_DIR / "backups"
EXPORT_DIR = PROJECT_ROOT / "reports" / "exports"
PROJECT_DOCUMENT_DIR = PROJECT_ROOT / "reports" / "project_documents"
LOG_DIR = PROJECT_ROOT / "logs"


@dataclass(frozen=True)
class ThemeColors:
    """Sunwise brand colors used by the PySide6-Fluent-Widgets UI."""

    green: str = "#1B5E20"
    yellow: str = "#FBC02D"


THEME = ThemeColors()


def ensure_app_directories() -> None:
    """Create runtime directories that the application may write to."""

    for directory in (
        DATABASE_PATH.parent,
        BACKUP_DIR,
        EXPORT_DIR,
        PROJECT_DOCUMENT_DIR,
        LOG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)

