"""Initialize the Sunwise SQLite database.

Running this module is safe on a new installation and on an existing
installation because the schema uses CREATE TABLE/INDEX IF NOT EXISTS and
INSERT OR IGNORE for seed data.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Optional

from config.settings import DATABASE_PATH, SCHEMA_PATH, ensure_app_directories


def initialize_database(
    database_path: Optional[Path] = None,
    schema_path: Path = SCHEMA_PATH,
) -> Path:
    """Create or upgrade the local database and return its path.

    ``sqlite3.connect`` creates the database file when it does not exist.
    Foreign keys are enabled for this connection before schema execution, and
    WAL mode is enabled so normal desktop reads do not unnecessarily block a
    write transaction.
    """

    target_path = Path(database_path or DATABASE_PATH).expanduser().resolve()
    schema_file = Path(schema_path).expanduser().resolve()

    if not schema_file.is_file():
        raise FileNotFoundError(f"SQLite schema file not found: {schema_file}")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    schema_sql = schema_file.read_text(encoding="utf-8")

    connection = sqlite3.connect(target_path)
    try:
        # These PRAGMAs apply to this connection. WAL is persisted by SQLite;
        # foreign_keys must be enabled for every connection opened by the app.
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA busy_timeout = 5000")

        # schema.sql owns its BEGIN/COMMIT so all DDL and seed data execute as
        # one unit. executescript also handles the existing SQL comments.
        connection.executescript(schema_sql)
        _apply_compatibility_migrations(connection)

        foreign_keys = connection.execute("PRAGMA foreign_keys").fetchone()[0]
        journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
        if foreign_keys != 1:
            raise RuntimeError("SQLite foreign-key enforcement could not be enabled")
        if str(journal_mode).lower() != "wal":
            raise RuntimeError(f"SQLite WAL mode could not be enabled: {journal_mode}")
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    return target_path


def _apply_compatibility_migrations(connection: sqlite3.Connection) -> None:
    """Apply additive changes to databases created by earlier schema versions."""

    purchase_order_columns = {
        str(row[1])
        for row in connection.execute("PRAGMA table_info(purchase_orders)").fetchall()
    }
    if "purchase_request_id" not in purchase_order_columns:
        connection.execute(
            """
            ALTER TABLE purchase_orders
            ADD COLUMN purchase_request_id INTEGER
            REFERENCES purchase_requests(id)
            """
        )
    allocation_item_columns = {
        str(row[1])
        for row in connection.execute(
            "PRAGMA table_info(project_material_allocation_items)"
        ).fetchall()
    }
    if "unit_price" not in allocation_item_columns:
        connection.execute(
            """
            ALTER TABLE project_material_allocation_items
            ADD COLUMN unit_price NUMERIC NOT NULL DEFAULT 0
            """
        )
    connection.commit()


def main() -> None:
    """Command-line entry point for ``python -m database.init_db``."""

    ensure_app_directories()
    database_path = initialize_database()
    print(f"Sunwise database initialized: {database_path}")


if __name__ == "__main__":
    main()
