"""SQLite persistence for purchase requests, POs and receiving."""

from __future__ import annotations

import json
import platform
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from config.settings import DATABASE_PATH
from models.purchase_order import PurchaseOrder, PurchaseOrderItem, PurchaseRequest


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class PurchaseOrderRepository:
    """Transaction boundary for the procurement workflow."""

    def __init__(self, database_path: Path = DATABASE_PATH) -> None:
        self.database_path = Path(database_path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def list_purchase_requests(self, status: str = "ALL") -> list[PurchaseRequest]:
        status_clause = "" if status == "ALL" else "AND pr.status = ?"
        params: tuple[str, ...] = () if status == "ALL" else (status,)
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT pr.id, pr.request_number, pr.status, pr.requested_by,
                       u.full_name AS requester_name, pr.approved_by, pr.notes,
                       pr.created_at, COUNT(pri.id) AS item_count,
                       COALESCE(SUM(pri.requested_quantity * pri.estimated_unit_cost), 0) AS total_estimated
                FROM purchase_requests AS pr
                JOIN users AS u ON u.id = pr.requested_by
                LEFT JOIN purchase_request_items AS pri
                  ON pri.purchase_request_id = pr.id
                WHERE 1 = 1 {status_clause}
                GROUP BY pr.id, pr.request_number, pr.status, pr.requested_by,
                         u.full_name, pr.approved_by, pr.notes, pr.created_at
                ORDER BY pr.created_at DESC, pr.id DESC
                """,
                params,
            ).fetchall()
        return [
            PurchaseRequest(
                id=int(row["id"]),
                request_number=str(row["request_number"]),
                status=str(row["status"]),
                requested_by=int(row["requested_by"]),
                requester_name=str(row["requester_name"]),
                approved_by=row["approved_by"],
                notes=row["notes"],
                created_at=str(row["created_at"]),
                item_count=int(row["item_count"] or 0),
                total_estimated=float(row["total_estimated"] or 0),
            )
            for row in rows
        ]

    def get_purchase_request_items(self, request_id: int) -> list[tuple[int, str, str, int, float]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT i.id, i.item_code, i.item_name, pri.requested_quantity,
                       pri.estimated_unit_cost
                FROM purchase_request_items AS pri
                JOIN inventory_items AS i ON i.id = pri.item_id
                WHERE pri.purchase_request_id = ?
                ORDER BY i.item_name
                """,
                (request_id,),
            ).fetchall()
        return [
            (int(row["id"]), str(row["item_code"]), str(row["item_name"]),
             int(row["requested_quantity"]), float(row["estimated_unit_cost"]))
            for row in rows
        ]

    def create_purchase_request(
        self,
        item_id: int,
        quantity: int,
        estimated_unit_cost: float,
        requested_by: int,
        notes: str | None,
    ) -> PurchaseRequest:
        with self._connect() as connection:
            item = connection.execute(
                "SELECT id FROM inventory_items WHERE id = ? AND is_active = 1",
                (item_id,),
            ).fetchone()
            if item is None:
                raise LookupError("Active inventory item not found")
            request_number = f"PR-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
            cursor = connection.execute(
                """
                INSERT INTO purchase_requests
                    (request_number, status, requested_by, notes, created_at, updated_at)
                VALUES (?, 'DRAFT', ?, ?, ?, ?)
                """,
                (request_number, requested_by, notes, _utc_now(), _utc_now()),
            )
            request_id = int(cursor.lastrowid)
            connection.execute(
                """
                INSERT INTO purchase_request_items
                    (purchase_request_id, item_id, requested_quantity, estimated_unit_cost)
                VALUES (?, ?, ?, ?)
                """,
                (request_id, item_id, quantity, estimated_unit_cost),
            )
            self._audit(
                connection, requested_by, "PURCHASE_REQUEST_CREATED", "PURCHASE_REQUEST",
                request_id, {"request_number": request_number},
            )
        request = next((r for r in self.list_purchase_requests() if r.id == request_id), None)
        if request is None:
            raise RuntimeError("Created purchase request could not be reloaded")
        return request

    def submit_purchase_request(self, request_id: int, user_id: int) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE purchase_requests
                SET status = 'PENDING_APPROVAL', updated_at = ?
                WHERE id = ? AND requested_by = ? AND status = 'DRAFT'
                """,
                (_utc_now(), request_id, user_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Only your draft purchase request can be submitted")
            self._audit(connection, user_id, "PURCHASE_REQUEST_SUBMITTED", "PURCHASE_REQUEST", request_id, None)

    def approve_purchase_request(self, request_id: int, admin_user_id: int) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE purchase_requests
                SET status = 'APPROVED', approved_by = ?, approved_at = ?, updated_at = ?
                WHERE id = ? AND status = 'PENDING_APPROVAL'
                """,
                (admin_user_id, _utc_now(), _utc_now(), request_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Only pending purchase requests can be approved")
            self._audit(connection, admin_user_id, "PURCHASE_REQUEST_APPROVED", "PURCHASE_REQUEST", request_id, None)

    def reject_purchase_request(self, request_id: int, admin_user_id: int, reason: str) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE purchase_requests
                SET status = 'REJECTED', approved_by = ?, approved_at = ?,
                    notes = COALESCE(notes || char(10), '') || ?, updated_at = ?
                WHERE id = ? AND status = 'PENDING_APPROVAL'
                """,
                (admin_user_id, _utc_now(), f"Rejection: {reason}", _utc_now(), request_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Only pending purchase requests can be rejected")
            self._audit(connection, admin_user_id, "PURCHASE_REQUEST_REJECTED", "PURCHASE_REQUEST", request_id, {"reason": reason})

    def list_purchase_orders(self, status: str = "ALL") -> list[PurchaseOrder]:
        status_clause = "" if status == "ALL" else "AND po.status = ?"
        params: tuple[str, ...] = () if status == "ALL" else (status,)
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT po.id, po.po_number, po.purchase_request_id,
                       pr.request_number AS purchase_request_number, po.supplier_id,
                       s.supplier_name, po.status, po.order_date, po.total_amount,
                       po.created_by, po.approved_by, po.confirmed_by,
                       COUNT(poi.id) AS item_count,
                       SUM(CASE WHEN poi.received_quantity > 0 THEN 1 ELSE 0 END) AS received_lines
                FROM purchase_orders AS po
                JOIN suppliers AS s ON s.id = po.supplier_id
                LEFT JOIN purchase_requests AS pr ON pr.id = po.purchase_request_id
                LEFT JOIN purchase_order_items AS poi ON poi.purchase_order_id = po.id
                WHERE 1 = 1 {status_clause}
                GROUP BY po.id, po.po_number, po.purchase_request_id, pr.request_number,
                         po.supplier_id, s.supplier_name, po.status, po.order_date,
                         po.total_amount, po.created_by, po.approved_by, po.confirmed_by
                ORDER BY po.order_date DESC, po.id DESC
                """,
                params,
            ).fetchall()
        return [
            PurchaseOrder(
                id=int(row["id"]), po_number=str(row["po_number"]),
                purchase_request_id=row["purchase_request_id"],
                purchase_request_number=row["purchase_request_number"],
                supplier_id=int(row["supplier_id"]), supplier_name=str(row["supplier_name"]),
                status=str(row["status"]), order_date=str(row["order_date"]),
                total_amount=float(row["total_amount"] or 0), created_by=int(row["created_by"]),
                approved_by=row["approved_by"], confirmed_by=row["confirmed_by"],
                item_count=int(row["item_count"] or 0), received_lines=int(row["received_lines"] or 0),
            )
            for row in rows
        ]

    def get_purchase_order_items(self, purchase_order_id: int) -> list[PurchaseOrderItem]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT poi.id, poi.purchase_order_id, poi.item_id, i.item_code, i.item_name,
                       poi.ordered_quantity, poi.received_quantity, poi.unit_cost
                FROM purchase_order_items AS poi
                JOIN inventory_items AS i ON i.id = poi.item_id
                WHERE poi.purchase_order_id = ?
                ORDER BY i.item_name
                """,
                (purchase_order_id,),
            ).fetchall()
        return [
            PurchaseOrderItem(
                id=int(row["id"]), purchase_order_id=int(row["purchase_order_id"]),
                item_id=int(row["item_id"]), item_code=str(row["item_code"]),
                item_name=str(row["item_name"]), ordered_quantity=int(row["ordered_quantity"]),
                received_quantity=int(row["received_quantity"]), unit_cost=float(row["unit_cost"] or 0),
            )
            for row in rows
        ]

    def convert_request_to_po(
        self,
        request_id: int,
        supplier_id: int,
        created_by: int,
        expected_delivery_date: str | None,
        notes: str | None,
    ) -> PurchaseOrder:
        with self._connect() as connection:
            request = connection.execute(
                "SELECT * FROM purchase_requests WHERE id = ? AND status = 'APPROVED'",
                (request_id,),
            ).fetchone()
            if request is None:
                raise ValueError("Only approved purchase requests can become purchase orders")
            supplier = connection.execute(
                "SELECT id FROM suppliers WHERE id = ? AND is_active = 1", (supplier_id,)
            ).fetchone()
            if supplier is None:
                raise LookupError("Active supplier not found")
            po_number = f"PO-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
            request_items = connection.execute(
                "SELECT * FROM purchase_request_items WHERE purchase_request_id = ?",
                (request_id,),
            ).fetchall()
            if not request_items:
                raise ValueError("Purchase request has no items")
            total = sum(int(row["requested_quantity"]) * float(row["estimated_unit_cost"]) for row in request_items)
            cursor = connection.execute(
                """
                INSERT INTO purchase_orders
                    (po_number, purchase_request_id, supplier_id, status, expected_delivery_date,
                     notes, total_amount, created_by, created_at, updated_at)
                VALUES (?, ?, ?, 'DRAFT', ?, ?, ?, ?, ?, ?)
                """,
                (po_number, request_id, supplier_id, expected_delivery_date, notes,
                 total, created_by, _utc_now(), _utc_now()),
            )
            po_id = int(cursor.lastrowid)
            for row in request_items:
                connection.execute(
                    """
                    INSERT INTO purchase_order_items
                        (purchase_order_id, item_id, ordered_quantity, unit_cost)
                    VALUES (?, ?, ?, ?)
                    """,
                    (po_id, row["item_id"], row["requested_quantity"], row["estimated_unit_cost"]),
                )
            connection.execute(
                "UPDATE purchase_requests SET status = 'CONVERTED_TO_PO', updated_at = ? WHERE id = ?",
                (_utc_now(), request_id),
            )
            self._audit(connection, created_by, "PURCHASE_REQUEST_CONVERTED_TO_PO", "PURCHASE_ORDER", po_id, {"po_number": po_number})
        return next(po for po in self.list_purchase_orders() if po.id == po_id)

    def submit_purchase_order(self, po_id: int, user_id: int) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE purchase_orders SET status = 'PENDING_APPROVAL', updated_at = ? WHERE id = ? AND status = 'DRAFT'",
                (_utc_now(), po_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Only draft purchase orders can be submitted")
            self._audit(connection, user_id, "PURCHASE_ORDER_SUBMITTED", "PURCHASE_ORDER", po_id, None)
            connection.execute(
                "INSERT INTO approvals (request_type, reference_id, requested_by) "
                "SELECT 'PURCHASE_ORDER', id, created_by FROM purchase_orders "
                "WHERE id = ? AND NOT EXISTS (SELECT 1 FROM approvals WHERE request_type='PURCHASE_ORDER' AND reference_id=? AND status='PENDING')",
                (po_id, po_id),
            )

    def approve_purchase_order(self, po_id: int, admin_user_id: int) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE purchase_orders SET status = 'APPROVED', approved_by = ?, updated_at = ? WHERE id = ? AND status = 'PENDING_APPROVAL'",
                (admin_user_id, _utc_now(), po_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Only pending purchase orders can be approved")
            self._audit(connection, admin_user_id, "PURCHASE_ORDER_APPROVED", "PURCHASE_ORDER", po_id, None)

    def receive_item(self, po_item_id: int, quantity: int, user_id: int, remarks: str | None) -> PurchaseOrder:
        if quantity <= 0:
            raise ValueError("Received quantity must be greater than zero")
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT poi.*, po.status AS po_status, po.po_number, i.physical_stock, i.reserved_stock
                FROM purchase_order_items AS poi
                JOIN purchase_orders AS po ON po.id = poi.purchase_order_id
                JOIN inventory_items AS i ON i.id = poi.item_id
                WHERE poi.id = ?
                """,
                (po_item_id,),
            ).fetchone()
            if row is None:
                raise LookupError("Purchase order item not found")
            if row["po_status"] not in ("APPROVED", "CONFIRMED"):
                raise ValueError("Purchase order must be approved before receiving")
            remaining = int(row["ordered_quantity"]) - int(row["received_quantity"])
            if quantity > remaining:
                raise ValueError(f"Only {remaining} units remain to be received")
            physical_before = int(row["physical_stock"])
            reserved_before = int(row["reserved_stock"])
            physical_after = physical_before + quantity
            connection.execute(
                "UPDATE purchase_order_items SET received_quantity = received_quantity + ? WHERE id = ?",
                (quantity, po_item_id),
            )
            connection.execute(
                "UPDATE inventory_items SET physical_stock = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (physical_after, row["item_id"]),
            )
            movement_key = f"PO_RECEIPT:{po_item_id}:{int(row['received_quantity']) + quantity}"
            connection.execute(
                """
                INSERT INTO stock_movements
                    (item_id, movement_type, quantity, physical_quantity_delta,
                     reserved_quantity_delta, physical_before, physical_after,
                     reserved_before, reserved_after, reference_type, reference_id,
                     idempotency_key, remarks, created_by, created_at)
                VALUES (?, 'PURCHASE_CONFIRMATION', ?, ?, 0, ?, ?, ?, ?,
                        'PURCHASE_ORDER_ITEM', ?, ?, ?, ?, ?)
                """,
                (row["item_id"], quantity, quantity, physical_before, physical_after,
                 reserved_before, reserved_before, po_item_id, movement_key, remarks,
                 user_id, _utc_now()),
            )
            remaining_after = remaining - quantity
            if remaining_after == 0:
                outstanding = connection.execute(
                    "SELECT COUNT(*) FROM purchase_order_items WHERE purchase_order_id = ? AND received_quantity < ordered_quantity",
                    (row["purchase_order_id"],),
                ).fetchone()[0]
                if outstanding == 0:
                    connection.execute(
                        "UPDATE purchase_orders SET status = 'CONFIRMED', confirmed_by = ?, confirmed_at = ?, updated_at = ? WHERE id = ?",
                        (user_id, _utc_now(), _utc_now(), row["purchase_order_id"]),
                    )
            self._audit(connection, user_id, "PURCHASE_ITEM_RECEIVED", "PURCHASE_ORDER_ITEM", po_item_id, {"quantity": quantity, "po_number": row["po_number"]})
        return next(po for po in self.list_purchase_orders() if po.id == row["purchase_order_id"])

    @staticmethod
    def _audit(
        connection: sqlite3.Connection,
        user_id: int,
        action: str,
        entity_type: str,
        entity_id: int,
        new_values: dict[str, object] | None,
    ) -> None:
        connection.execute(
            """
            INSERT INTO audit_logs
                (user_id, action, entity_type, entity_id, new_values, ip_or_machine, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, action, entity_type, entity_id,
             json.dumps(new_values) if new_values is not None else None,
             platform.node(), _utc_now()),
        )
