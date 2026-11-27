"""Transaction-safe persistence for project reservations and OR issuance."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from config.settings import DATABASE_PATH
from models.project_allocation import AllocationItem, Project, ProjectAllocation, QuotationReceipt


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ProjectAllocationRepository:
    def __init__(self, database_path: Path = DATABASE_PATH) -> None:
        self.database_path = Path(database_path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def list_projects(self) -> list[Project]:
        with self._connect() as c:
            rows = c.execute("""SELECT id, project_code, project_name, customer_name
                FROM projects WHERE status NOT IN ('COMPLETED', 'CANCELLED')
                ORDER BY project_name COLLATE NOCASE""").fetchall()
        return [Project(int(r['id']), r['project_code'], r['project_name'], r['customer_name']) for r in rows]

    def list_allocations(self) -> list[ProjectAllocation]:
        with self._connect() as c:
            rows = c.execute("""SELECT a.*, p.project_code, p.project_name, p.customer_name,
                    COUNT(i.id) item_count, COALESCE(SUM(i.requested_quantity * i.unit_price), 0) total_amount
                FROM project_material_allocations a JOIN projects p ON p.id=a.project_id
                LEFT JOIN project_material_allocation_items i ON i.allocation_id=a.id
                GROUP BY a.id ORDER BY a.created_at DESC""").fetchall()
        return [ProjectAllocation(int(r['id']), r['allocation_number'], int(r['project_id']), r['project_code'],
            r['project_name'], r['customer_name'], r['status'], r['allocation_date'], r['notes'],
            int(r['item_count']), float(r['total_amount'])) for r in rows]

    def get_allocation(self, allocation_id: int) -> ProjectAllocation:
        allocation = next((a for a in self.list_allocations() if a.id == allocation_id), None)
        if allocation is None:
            raise LookupError('Project allocation not found')
        return allocation

    def list_items(self, allocation_id: int) -> list[AllocationItem]:
        with self._connect() as c:
            rows = c.execute("""SELECT ai.*, i.item_code, i.item_name, i.unit_of_measure
                FROM project_material_allocation_items ai JOIN inventory_items i ON i.id=ai.item_id
                WHERE ai.allocation_id=? ORDER BY i.item_name COLLATE NOCASE""", (allocation_id,)).fetchall()
        return [AllocationItem(int(r['id']), int(r['allocation_id']), int(r['item_id']), r['item_code'], r['item_name'],
            r['unit_of_measure'], int(r['requested_quantity']), float(r['unit_price']), int(r['reserved_quantity']),
            int(r['issued_quantity'])) for r in rows]

    def create(self, project_id: int, lines: Iterable[tuple[int, int, float]], user_id: int, notes: str | None) -> ProjectAllocation:
        lines = list(lines)
        if not lines:
            raise ValueError('At least one material is required')
        with self._connect() as c:
            project = c.execute('SELECT id FROM projects WHERE id=?', (project_id,)).fetchone()
            if project is None:
                raise LookupError('Project not found')
            number = f'ALLOC-{datetime.now().strftime("%Y%m%d%H%M%S%f")}'
            cur = c.execute("""INSERT INTO project_material_allocations
                (allocation_number, project_id, notes, created_by) VALUES (?, ?, ?, ?)""",
                (number, project_id, notes, user_id))
            allocation_id = int(cur.lastrowid)
            for item_id, quantity, unit_price in lines:
                if quantity <= 0 or unit_price < 0:
                    raise ValueError('Quantity must be positive and unit price cannot be negative')
                c.execute("""INSERT INTO project_material_allocation_items
                    (allocation_id, item_id, requested_quantity, unit_price) VALUES (?, ?, ?, ?)""",
                    (allocation_id, item_id, quantity, unit_price))
            c.execute("INSERT INTO audit_logs (user_id, action, entity_type, entity_id, new_values) VALUES (?, ?, ?, ?, ?)",
                (user_id, 'CREATE', 'PROJECT_ALLOCATION', allocation_id, number))
        return self.get_allocation(allocation_id)

    def set_status(self, allocation_id: int, status: str, user_id: int, action: str) -> ProjectAllocation:
        with self._connect() as c:
            row = c.execute('SELECT status FROM project_material_allocations WHERE id=?', (allocation_id,)).fetchone()
            if row is None: raise LookupError('Project allocation not found')
            c.execute("UPDATE project_material_allocations SET status=?, updated_at=CURRENT_TIMESTAMP, approved_at=CASE WHEN ?='APPROVED' THEN CURRENT_TIMESTAMP ELSE approved_at END, approved_by=CASE WHEN ?='APPROVED' THEN ? ELSE approved_by END WHERE id=?",
                      (status, status, status, user_id, allocation_id))
            c.execute("INSERT INTO audit_logs (user_id, action, entity_type, entity_id, new_values) VALUES (?, ?, ?, ?, ?)",
                      (user_id, action, 'PROJECT_ALLOCATION', allocation_id, f'{row[0]} -> {status}'))
            if status == 'PENDING_APPROVAL':
                c.execute(
                    "INSERT INTO approvals (request_type, reference_id, requested_by) "
                    "SELECT 'MATERIAL_ALLOCATION', id, created_by FROM project_material_allocations "
                    "WHERE id=? AND NOT EXISTS (SELECT 1 FROM approvals WHERE request_type='MATERIAL_ALLOCATION' AND reference_id=? AND status='PENDING')",
                    (allocation_id, allocation_id),
                )
        return self.get_allocation(allocation_id)

    def reserve(self, allocation_id: int, user_id: int) -> ProjectAllocation:
        with self._connect() as c:
            c.execute('BEGIN IMMEDIATE')
            allocation = c.execute('SELECT status FROM project_material_allocations WHERE id=?', (allocation_id,)).fetchone()
            if allocation is None: raise LookupError('Project allocation not found')
            if allocation['status'] not in ('APPROVED', 'QUOTATION_ISSUED', 'OR_PENDING'):
                raise ValueError('Allocation must be approved before reservation')
            rows = c.execute('SELECT * FROM project_material_allocation_items WHERE allocation_id=?', (allocation_id,)).fetchall()
            for line in rows:
                qty = int(line['requested_quantity']) - int(line['reserved_quantity'])
                if qty <= 0: continue
                item = c.execute('SELECT * FROM inventory_items WHERE id=? AND is_active=1', (line['item_id'],)).fetchone()
                if item is None: raise LookupError(f"Inventory item {line['item_id']} not found")
                available = int(item['physical_stock']) - int(item['reserved_stock'])
                if available < qty: raise ValueError(f"Insufficient available stock for {item['item_name']} (available: {available})")
                before = int(item['reserved_stock'])
                c.execute('UPDATE inventory_items SET reserved_stock=reserved_stock+?, updated_at=CURRENT_TIMESTAMP WHERE id=?', (qty, line['item_id']))
                c.execute('UPDATE project_material_allocation_items SET reserved_quantity=reserved_quantity+? WHERE id=?', (qty, line['id']))
                c.execute("""INSERT INTO stock_movements (item_id, movement_type, quantity, physical_quantity_delta,
                    reserved_quantity_delta, physical_before, physical_after, reserved_before, reserved_after,
                    reference_type, reference_id, idempotency_key, remarks, created_by)
                    VALUES (?, 'ALLOCATION_RESERVE', ?, 0, ?, ?, ?, ?, ?, 'PROJECT_ALLOCATION', ?, ?, ?, ?)""",
                    (line['item_id'], qty, qty, item['physical_stock'], item['physical_stock'], before, before+qty,
                     allocation_id, f'ALLOCATION_RESERVE:{allocation_id}:{line["id"]}', 'Project material reservation', user_id))
            c.execute("UPDATE project_material_allocations SET status='OR_PENDING', updated_at=CURRENT_TIMESTAMP WHERE id=?", (allocation_id,))
            c.execute("INSERT INTO audit_logs (user_id, action, entity_type, entity_id, new_values) VALUES (?, ?, ?, ?, ?)",
                      (user_id, 'RESERVE', 'PROJECT_ALLOCATION', allocation_id, 'Reserved stock; physical stock unchanged'))
        return self.get_allocation(allocation_id)

    def issue_or(self, allocation_id: int, user_id: int) -> QuotationReceipt:
        with self._connect() as c:
            c.execute('BEGIN IMMEDIATE')
            a = c.execute('SELECT * FROM project_material_allocations WHERE id=?', (allocation_id,)).fetchone()
            if a is None: raise LookupError('Project allocation not found')
            if a['status'] not in ('OR_PENDING', 'QUOTATION_ISSUED'):
                raise ValueError('Materials must be reserved before generating an OR')
            lines = c.execute('SELECT * FROM project_material_allocation_items WHERE allocation_id=?', (allocation_id,)).fetchall()
            if not lines or any(int(x['reserved_quantity']) <= int(x['issued_quantity']) for x in lines):
                raise ValueError('No reserved materials remain to issue')
            for line in lines:
                qty = int(line['reserved_quantity']) - int(line['issued_quantity'])
                item = c.execute('SELECT * FROM inventory_items WHERE id=?', (line['item_id'],)).fetchone()
                if int(item['physical_stock']) < qty: raise ValueError(f"Physical stock is insufficient for {item['item_name']}")
                pb, rb = int(item['physical_stock']), int(item['reserved_stock'])
                c.execute('UPDATE inventory_items SET physical_stock=physical_stock-?, reserved_stock=reserved_stock-?, updated_at=CURRENT_TIMESTAMP WHERE id=?', (qty, qty, line['item_id']))
                c.execute('UPDATE project_material_allocation_items SET issued_quantity=issued_quantity+? WHERE id=?', (qty, line['id']))
                c.execute("""INSERT INTO stock_movements (item_id, movement_type, quantity, physical_quantity_delta,
                    reserved_quantity_delta, physical_before, physical_after, reserved_before, reserved_after,
                    reference_type, reference_id, idempotency_key, remarks, created_by)
                    VALUES (?, 'OR_DEDUCTION', ?, ?, ?, ?, ?, ?, ?, 'PROJECT_ALLOCATION', ?, ?, ?, ?)""",
                    (line['item_id'], qty, -qty, -qty, pb, pb-qty, rb, rb-qty, allocation_id,
                     f'OR_DEDUCTION:{allocation_id}:{line["id"]}', 'Official Receipt stock issue', user_id))
            number = f'OR-{datetime.now().strftime("%Y%m%d%H%M%S%f")}'
            amount = c.execute('SELECT COALESCE(SUM(requested_quantity * unit_price), 0) FROM project_material_allocation_items WHERE allocation_id=?', (allocation_id,)).fetchone()[0]
            cur = c.execute("""INSERT INTO quotations_receipts
                (project_id, allocation_id, document_type, document_number, amount, generated_by)
                VALUES (?, ?, 'OR', ?, ?, ?)""", (a['project_id'], allocation_id, number, amount, user_id))
            c.execute("UPDATE project_material_allocations SET status='FULFILLED', or_generated_at=CURRENT_TIMESTAMP, or_generated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (user_id, allocation_id))
            c.execute("INSERT INTO audit_logs (user_id, action, entity_type, entity_id, new_values) VALUES (?, ?, ?, ?, ?)", (user_id, 'GENERATE_OR', 'PROJECT_ALLOCATION', allocation_id, number))
            receipt_id = int(cur.lastrowid)
        return QuotationReceipt(receipt_id, allocation_id, 'OR', number, datetime.now().date().isoformat(), float(amount))

    def create_document(self, allocation_id: int, document_type: str, user_id: int) -> QuotationReceipt:
        with self._connect() as c:
            a = c.execute('SELECT project_id FROM project_material_allocations WHERE id=?', (allocation_id,)).fetchone()
            if a is None: raise LookupError('Project allocation not found')
            existing = c.execute('SELECT * FROM quotations_receipts WHERE allocation_id=? AND document_type=?', (allocation_id, document_type)).fetchone()
            if existing:
                return QuotationReceipt(int(existing['id']), allocation_id, document_type, existing['document_number'], existing['document_date'], float(existing['amount']))
            number = f'{"QUO" if document_type == "QUOTATION" else "OR"}-{datetime.now().strftime("%Y%m%d%H%M%S%f")}'
            amount = c.execute('SELECT COALESCE(SUM(requested_quantity * unit_price), 0) FROM project_material_allocation_items WHERE allocation_id=?', (allocation_id,)).fetchone()[0]
            cur = c.execute("INSERT INTO quotations_receipts (project_id, allocation_id, document_type, document_number, amount, generated_by) VALUES (?, ?, ?, ?, ?, ?)", (a['project_id'], allocation_id, document_type, number, amount, user_id))
            if document_type == 'QUOTATION': c.execute("UPDATE project_material_allocations SET status='QUOTATION_ISSUED', updated_at=CURRENT_TIMESTAMP WHERE id=?", (allocation_id,))
            c.execute("INSERT INTO audit_logs (user_id, action, entity_type, entity_id, new_values) VALUES (?, ?, ?, ?, ?)", (user_id, f'GENERATE_{document_type}', 'PROJECT_ALLOCATION', allocation_id, number))
        return QuotationReceipt(int(cur.lastrowid), allocation_id, document_type, number, datetime.now().date().isoformat(), float(amount))
