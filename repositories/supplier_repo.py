"""SQLite persistence for suppliers and supplier purchase history."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from config.settings import DATABASE_PATH
from models.supplier import Supplier, SupplierPurchase


class SupplierRepository:
    """Repository for supplier master data and purchase history queries."""

    def __init__(self, database_path: Path = DATABASE_PATH) -> None:
        self.database_path = Path(database_path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    @staticmethod
    def _supplier_from_row(row: sqlite3.Row) -> Supplier:
        return Supplier(
            id=int(row["id"]),
            supplier_code=str(row["supplier_code"]),
            supplier_name=str(row["supplier_name"]),
            contact_person=row["contact_person"],
            phone=row["phone"],
            email=row["email"],
            address=row["address"],
            tax_id=row["tax_id"],
            is_active=bool(row["is_active"]),
        )

    def list_suppliers(self, search: str = "", active_only: bool = True) -> list[Supplier]:
        clauses: list[str] = []
        parameters: list[str] = []
        if active_only:
            clauses.append("is_active = 1")
        if search.strip():
            clauses.append("(supplier_code LIKE ? OR supplier_name LIKE ? OR contact_person LIKE ? OR email LIKE ?)")
            value = f"%{search.strip()}%"
            parameters.extend((value, value, value, value))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT id, supplier_code, supplier_name, contact_person, phone,
                       email, address, tax_id, is_active
                FROM suppliers
                {where}
                ORDER BY supplier_name COLLATE NOCASE, supplier_code COLLATE NOCASE
                """,
                parameters,
            ).fetchall()
        return [self._supplier_from_row(row) for row in rows]

    def get_supplier(self, supplier_id: int) -> Supplier | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, supplier_code, supplier_name, contact_person, phone,
                       email, address, tax_id, is_active
                FROM suppliers WHERE id = ?
                """,
                (supplier_id,),
            ).fetchone()
        return self._supplier_from_row(row) if row else None

    def create_supplier(
        self,
        supplier_code: str,
        supplier_name: str,
        contact_person: str | None,
        phone: str | None,
        email: str | None,
        address: str | None,
        tax_id: str | None,
    ) -> Supplier:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO suppliers
                    (supplier_code, supplier_name, contact_person, phone, email, address, tax_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (supplier_code, supplier_name, contact_person, phone, email, address, tax_id),
            )
            supplier_id = int(cursor.lastrowid)
        supplier = self.get_supplier(supplier_id)
        if supplier is None:
            raise RuntimeError("Created supplier could not be reloaded")
        return supplier

    def update_supplier(
        self,
        supplier_id: int,
        supplier_code: str,
        supplier_name: str,
        contact_person: str | None,
        phone: str | None,
        email: str | None,
        address: str | None,
        tax_id: str | None,
    ) -> Supplier:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE suppliers
                SET supplier_code = ?, supplier_name = ?, contact_person = ?, phone = ?,
                    email = ?, address = ?, tax_id = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    supplier_code,
                    supplier_name,
                    contact_person,
                    phone,
                    email,
                    address,
                    tax_id,
                    supplier_id,
                ),
            )
            if cursor.rowcount != 1:
                raise LookupError("Supplier not found")
        supplier = self.get_supplier(supplier_id)
        if supplier is None:
            raise RuntimeError("Updated supplier could not be reloaded")
        return supplier

    def archive_supplier(self, supplier_id: int) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE suppliers
                SET is_active = 0, updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND is_active = 1
                """,
                (supplier_id,),
            )
            if cursor.rowcount != 1:
                raise LookupError("Active supplier not found")

    def purchase_history(self, supplier_id: int, limit: int = 100) -> list[SupplierPurchase]:
        safe_limit = max(1, min(int(limit), 500))
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT po.id AS purchase_order_id, po.po_number, po.order_date,
                       po.status, po.total_amount, COUNT(poi.id) AS item_count
                FROM purchase_orders AS po
                LEFT JOIN purchase_order_items AS poi
                  ON poi.purchase_order_id = po.id
                WHERE po.supplier_id = ?
                GROUP BY po.id, po.po_number, po.order_date, po.status, po.total_amount
                ORDER BY po.order_date DESC, po.id DESC
                LIMIT ?
                """,
                (supplier_id, safe_limit),
            ).fetchall()
        return [
            SupplierPurchase(
                purchase_order_id=int(row["purchase_order_id"]),
                po_number=str(row["po_number"]),
                order_date=str(row["order_date"]),
                status=str(row["status"]),
                total_amount=float(row["total_amount"] or 0),
                item_count=int(row["item_count"] or 0),
            )
            for row in rows
        ]
