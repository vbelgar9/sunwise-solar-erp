"""SQLite persistence for inventory items and stock transactions."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.settings import DATABASE_PATH
from models.inventory import InventoryFilters, InventoryItem, StockOutRequest


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class InventoryRepository:
    """Repository with transaction-safe inventory operations."""

    def __init__(self, database_path: Path = DATABASE_PATH) -> None:
        self.database_path = Path(database_path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    @staticmethod
    def _item_from_row(row: sqlite3.Row) -> InventoryItem:
        return InventoryItem(
            id=int(row["id"]),
            item_code=str(row["item_code"]),
            item_name=str(row["item_name"]),
            description=row["description"],
            category_id=row["category_id"],
            category_name=row["category_name"],
            unit_of_measure=str(row["unit_of_measure"]),
            physical_stock=int(row["physical_stock"]),
            reserved_stock=int(row["reserved_stock"]),
            available_stock=int(row["available_stock"]),
            reorder_level=int(row["reorder_level"]),
            is_active=bool(row["is_active"]),
        )

    def list_items(self, filters: InventoryFilters = InventoryFilters()) -> list[InventoryItem]:
        clauses: list[str] = []
        parameters: list[Any] = []
        if filters.active_only:
            clauses.append("i.is_active = 1")
        if filters.search.strip():
            clauses.append("(i.item_code LIKE ? OR i.item_name LIKE ? OR i.description LIKE ?)")
            search = f"%{filters.search.strip()}%"
            parameters.extend((search, search, search))
        if filters.category_id is not None:
            clauses.append("i.category_id = ?")
            parameters.append(filters.category_id)
        if filters.stock_status == "LOW_STOCK":
            clauses.append("i.available_stock > 0 AND i.available_stock <= i.reorder_level")
        elif filters.stock_status == "OUT_OF_STOCK":
            clauses.append("i.available_stock = 0")
        elif filters.stock_status == "IN_STOCK":
            clauses.append("i.available_stock > 0")

        where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT i.id, i.item_code, i.item_name, i.description, i.category_id,
                       c.name AS category_name, i.unit_of_measure, i.physical_stock,
                       i.reserved_stock, i.available_stock, i.reorder_level, i.is_active
                FROM inventory_items AS i
                LEFT JOIN item_categories AS c ON c.id = i.category_id
                {where_clause}
                ORDER BY i.item_name COLLATE NOCASE, i.item_code COLLATE NOCASE
                """,
                parameters,
            ).fetchall()
        return [self._item_from_row(row) for row in rows]

    def get_item(self, item_id: int) -> InventoryItem | None:
        items = self.list_items(InventoryFilters(active_only=False))
        return next((item for item in items if item.id == item_id), None)

    def get_categories(self) -> list[tuple[int, str]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, name FROM item_categories WHERE is_active = 1 ORDER BY name"
            ).fetchall()
        return [(int(row["id"]), str(row["name"])) for row in rows]

    def create_item(
        self,
        item_code: str,
        item_name: str,
        description: str | None,
        category_id: int | None,
        unit_of_measure: str,
        reorder_level: int,
    ) -> InventoryItem:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO inventory_items
                    (item_code, item_name, description, category_id, unit_of_measure, reorder_level)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (item_code, item_name, description, category_id, unit_of_measure, reorder_level),
            )
            item_id = int(cursor.lastrowid)
        item = self.get_item(item_id)
        if item is None:
            raise RuntimeError("Created inventory item could not be reloaded")
        return item

    def update_item(
        self,
        item_id: int,
        item_code: str,
        item_name: str,
        description: str | None,
        category_id: int | None,
        unit_of_measure: str,
        reorder_level: int,
    ) -> InventoryItem:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE inventory_items
                SET item_code = ?, item_name = ?, description = ?, category_id = ?,
                    unit_of_measure = ?, reorder_level = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    item_code,
                    item_name,
                    description,
                    category_id,
                    unit_of_measure,
                    reorder_level,
                    item_id,
                ),
            )
            if cursor.rowcount != 1:
                raise LookupError("Inventory item not found")
        item = self.get_item(item_id)
        if item is None:
            raise RuntimeError("Updated inventory item could not be reloaded")
        return item

    def archive_item(self, item_id: int) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE inventory_items
                SET is_active = 0, updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND is_active = 1
                """,
                (item_id,),
            )
            if cursor.rowcount != 1:
                raise LookupError("Active inventory item not found")

    def stock_in(self, item_id: int, quantity: int, user_id: int, remarks: str | None) -> InventoryItem:
        return self._apply_stock_change(
            item_id=item_id,
            physical_delta=quantity,
            reserved_delta=0,
            movement_type="PURCHASE_CONFIRMATION",
            user_id=user_id,
            remarks=remarks,
            reference_type="STOCK_IN",
        )

    def adjust_stock(
        self,
        item_id: int,
        physical_delta: int,
        user_id: int,
        remarks: str,
    ) -> InventoryItem:
        return self._apply_stock_change(
            item_id=item_id,
            physical_delta=physical_delta,
            reserved_delta=0,
            movement_type="MANUAL_ADJUSTMENT",
            user_id=user_id,
            remarks=remarks,
            reference_type="INVENTORY_ADJUSTMENT",
        )

    def _apply_stock_change(
        self,
        item_id: int,
        physical_delta: int,
        reserved_delta: int,
        movement_type: str,
        user_id: int,
        remarks: str | None,
        reference_type: str,
        reference_id: int | None = None,
    ) -> InventoryItem:
        if physical_delta == 0 and reserved_delta == 0:
            raise ValueError("Stock change cannot be zero")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM inventory_items WHERE id = ? AND is_active = 1",
                (item_id,),
            ).fetchone()
            if row is None:
                raise LookupError("Active inventory item not found")
            physical_before = int(row["physical_stock"])
            reserved_before = int(row["reserved_stock"])
            physical_after = physical_before + physical_delta
            reserved_after = reserved_before + reserved_delta
            if physical_after < 0:
                raise ValueError("Physical stock cannot become negative")
            if reserved_after < 0:
                raise ValueError("Reserved stock cannot become negative")
            if reserved_after > physical_after:
                raise ValueError("Reserved stock cannot exceed physical stock")
            connection.execute(
                """
                UPDATE inventory_items
                SET physical_stock = ?, reserved_stock = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (physical_after, reserved_after, item_id),
            )
            connection.execute(
                """
                INSERT INTO stock_movements
                    (item_id, movement_type, quantity, physical_quantity_delta,
                     reserved_quantity_delta, physical_before, physical_after,
                     reserved_before, reserved_after, reference_type, reference_id,
                     idempotency_key, remarks, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    movement_type,
                    abs(physical_delta) + abs(reserved_delta),
                    physical_delta,
                    reserved_delta,
                    physical_before,
                    physical_after,
                    reserved_before,
                    reserved_after,
                    reference_type,
                    reference_id,
                    f"{reference_type}:{item_id}:{_utc_now()}:{physical_delta}:{reserved_delta}",
                    remarks,
                    user_id,
                    _utc_now(),
                ),
            )
        item = self.get_item(item_id)
        if item is None:
            raise RuntimeError("Inventory item could not be reloaded")
        return item

    def create_stock_out_request(
        self,
        item_id: int,
        quantity: int,
        user_id: int,
        notes: str | None,
    ) -> StockOutRequest:
        with self._connect() as connection:
            item = connection.execute(
                "SELECT * FROM inventory_items WHERE id = ? AND is_active = 1",
                (item_id,),
            ).fetchone()
            if item is None:
                raise LookupError("Active inventory item not found")
            available = int(item["physical_stock"]) - int(item["reserved_stock"])
            if quantity <= 0:
                raise ValueError("Requested quantity must be greater than zero")
            if quantity > available:
                raise ValueError(f"Only {available} units are available for request")

            request_number = f"SOR-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
            cursor = connection.execute(
                """
                INSERT INTO stock_out_requests
                    (request_number, status, requested_by, notes, created_at)
                VALUES (?, 'PENDING_APPROVAL', ?, ?, ?)
                """,
                (request_number, user_id, notes, _utc_now()),
            )
            request_id = int(cursor.lastrowid)
            connection.execute(
                """
                INSERT INTO stock_out_request_items
                    (request_id, item_id, requested_quantity, reserved_quantity)
                VALUES (?, ?, ?, ?)
                """,
                (request_id, item_id, quantity, quantity),
            )

            physical_before = int(item["physical_stock"])
            reserved_before = int(item["reserved_stock"])
            reserved_after = reserved_before + quantity
            connection.execute(
                "UPDATE inventory_items SET reserved_stock = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (reserved_after, item_id),
            )
            connection.execute(
                """
                INSERT INTO stock_movements
                    (item_id, movement_type, quantity, physical_quantity_delta,
                     reserved_quantity_delta, physical_before, physical_after,
                     reserved_before, reserved_after, reference_type, reference_id,
                     idempotency_key, remarks, created_by, created_at)
                VALUES (?, 'ALLOCATION_RESERVE', ?, 0, ?, ?, ?, ?, ?,
                        'STOCK_OUT_REQUEST', ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    quantity,
                    quantity,
                    physical_before,
                    physical_before,
                    reserved_before,
                    reserved_after,
                    request_id,
                    f"STOCK_OUT_REQUEST:{request_id}",
                    notes,
                    user_id,
                    _utc_now(),
                ),
            )
            row = connection.execute(
                """
                SELECT r.id, r.request_number, r.status, i.item_id, inv.item_name,
                       i.requested_quantity, i.reserved_quantity, r.requested_by, r.created_at
                FROM stock_out_requests AS r
                JOIN stock_out_request_items AS i ON i.request_id = r.id
                JOIN inventory_items AS inv ON inv.id = i.item_id
                WHERE r.id = ?
                """,
                (request_id,),
            ).fetchone()
        return StockOutRequest(
            id=int(row["id"]),
            request_number=str(row["request_number"]),
            status=str(row["status"]),
            item_id=int(row["item_id"]),
            item_name=str(row["item_name"]),
            requested_quantity=int(row["requested_quantity"]),
            reserved_quantity=int(row["reserved_quantity"]),
            requested_by=int(row["requested_by"]),
            created_at=str(row["created_at"]),
        )
