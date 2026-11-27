"""Read-only dashboard queries for the Sunwise ERP."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from config.settings import DATABASE_PATH


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True, slots=True)
class DashboardKpis:
    inventory_value: float
    sku_count: int
    available_units: int
    low_stock_alerts: int
    out_of_stock_items: int
    active_projects: int
    pending_approvals: int
    unread_notifications: int


class DashboardRepository:
    """Repository containing dashboard-only aggregate queries."""

    def __init__(self, database_path: Path = DATABASE_PATH) -> None:
        self.database_path = Path(database_path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def get_kpis(self, user_id: int | None = None) -> DashboardKpis:
        """Return current KPI values from inventory and workflow tables."""

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT
                    COALESCE((
                        SELECT SUM(i.physical_stock * COALESCE((
                            SELECT poi.unit_cost
                            FROM purchase_order_items AS poi
                            JOIN purchase_orders AS latest_po
                              ON latest_po.id = poi.purchase_order_id
                            WHERE poi.item_id = i.id
                              AND latest_po.status = 'CONFIRMED'
                            ORDER BY latest_po.confirmed_at DESC, latest_po.id DESC
                            LIMIT 1
                        ), 0))
                        FROM inventory_items AS i
                        WHERE i.is_active = 1
                    ), 0) AS inventory_value,
                    (SELECT COUNT(*) FROM inventory_items WHERE is_active = 1) AS sku_count,
                    COALESCE((SELECT SUM(available_stock)
                              FROM inventory_items WHERE is_active = 1), 0) AS available_units,
                    (SELECT COUNT(*)
                     FROM inventory_items
                     WHERE is_active = 1
                       AND available_stock > 0
                       AND available_stock <= reorder_level) AS low_stock_alerts,
                    (SELECT COUNT(*)
                     FROM inventory_items
                     WHERE is_active = 1 AND available_stock = 0) AS out_of_stock_items,
                    (SELECT COUNT(*)
                     FROM projects
                     WHERE status IN ('ACTIVE', 'INSTALLATION_SCHEDULED')) AS active_projects,
                    (SELECT COUNT(*) FROM approvals WHERE status = 'PENDING') AS pending_approvals,
                    (SELECT COUNT(*) FROM notifications
                     WHERE is_read = 0 AND (? IS NULL OR user_id = ?)) AS unread_notifications
                """,
                (user_id, user_id),
            ).fetchone()

        return DashboardKpis(
            inventory_value=float(row["inventory_value"] or 0),
            sku_count=int(row["sku_count"] or 0),
            available_units=int(row["available_units"] or 0),
            low_stock_alerts=int(row["low_stock_alerts"] or 0),
            out_of_stock_items=int(row["out_of_stock_items"] or 0),
            active_projects=int(row["active_projects"] or 0),
            pending_approvals=int(row["pending_approvals"] or 0),
            unread_notifications=int(row["unread_notifications"] or 0),
        )

    def get_stock_by_category(self) -> list[tuple[str, int]]:
        """Return available units grouped by item category."""

        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT COALESCE(c.name, 'Uncategorized') AS category_name,
                       COALESCE(SUM(i.available_stock), 0) AS available_units
                FROM inventory_items AS i
                LEFT JOIN item_categories AS c ON c.id = i.category_id
                WHERE i.is_active = 1
                GROUP BY COALESCE(c.name, 'Uncategorized')
                HAVING SUM(i.available_stock) > 0
                ORDER BY available_units DESC, category_name
                """
            ).fetchall()
        return [(str(row["category_name"]), int(row["available_units"])) for row in rows]

    def get_project_statuses(self) -> list[tuple[str, int]]:
        """Return project counts grouped by lifecycle status."""

        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT status, COUNT(*) AS project_count
                FROM projects
                GROUP BY status
                ORDER BY project_count DESC, status
                """
            ).fetchall()
        return [(str(row["status"]), int(row["project_count"])) for row in rows]

    def get_recent_activity(self, limit: int = 8) -> list[dict[str, str | int | None]]:
        """Return the most recent auditable actions for the activity feed."""

        safe_limit = max(1, min(int(limit), 50))
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT a.action, a.entity_type, a.entity_id, a.created_at,
                       COALESCE(u.full_name, 'System') AS actor
                FROM audit_logs AS a
                LEFT JOIN users AS u ON u.id = a.user_id
                ORDER BY a.created_at DESC, a.id DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_low_stock_items(self, limit: int = 8) -> list[dict[str, str | int]]:
        """Return the most urgent low-stock items for the dashboard."""

        safe_limit = max(1, min(int(limit), 50))
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT item_code, item_name, unit_of_measure,
                       available_stock, reorder_level
                FROM inventory_items
                WHERE is_active = 1 AND available_stock <= reorder_level
                ORDER BY available_stock ASC, item_name
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [dict(row) for row in rows]
