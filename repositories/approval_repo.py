"""Centralized approval queue persistence."""
from __future__ import annotations
import sqlite3
from pathlib import Path
from config.settings import DATABASE_PATH
from models.approval import Approval

class ApprovalRepository:
    def __init__(self, database_path: Path = DATABASE_PATH): self.database_path = Path(database_path)
    def _connect(self):
        c = sqlite3.connect(self.database_path); c.row_factory = sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON'); c.execute('PRAGMA busy_timeout=5000'); return c
    def list_queue(self, status: str = 'PENDING') -> list[Approval]:
        where = '' if status == 'ALL' else 'WHERE a.status=?'; params=() if status == 'ALL' else (status,)
        with self._connect() as c:
            rows = c.execute(f"""SELECT a.*, u.full_name requester_name,
                CASE WHEN a.request_type='PURCHASE_ORDER' THEN po.po_number ELSE ma.allocation_number END reference_number
                FROM approvals a JOIN users u ON u.id=a.requested_by
                LEFT JOIN purchase_orders po ON a.request_type='PURCHASE_ORDER' AND po.id=a.reference_id
                LEFT JOIN project_material_allocations ma ON a.request_type='MATERIAL_ALLOCATION' AND ma.id=a.reference_id
                {where} ORDER BY a.requested_at ASC""", params).fetchall()
        return [Approval(int(r['id']),r['request_type'],int(r['reference_id']),r['status'],int(r['requested_by']),r['requester_name'],r['requested_at'],r['decision_remarks'],r['reference_number'] or f"#{r['reference_id']}") for r in rows]
    def decide(self, approval_id: int, status: str, admin_id: int, remarks: str) -> Approval:
        if status not in ('APPROVED','REJECTED','RETURNED'): raise ValueError('Invalid approval decision')
        with self._connect() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT * FROM approvals WHERE id=? AND status=?',(approval_id,'PENDING')).fetchone()
            if row is None: raise ValueError('Only pending approvals can be decided')
            c.execute("UPDATE approvals SET status=?, decided_by=?, decided_at=CURRENT_TIMESTAMP, decision_remarks=? WHERE id=?",(status,admin_id,remarks.strip() or None,approval_id))
            if row['request_type']=='PURCHASE_ORDER':
                target='APPROVED' if status=='APPROVED' else ('REJECTED' if status=='REJECTED' else 'PENDING_APPROVAL')
                c.execute('UPDATE purchase_orders SET status=?, approved_by=CASE WHEN ?=\'APPROVED\' THEN ? ELSE approved_by END, notes=CASE WHEN ?<>\'\' THEN COALESCE(notes || char(10), \'\') || ? ELSE notes END, updated_at=CURRENT_TIMESTAMP WHERE id=?',(target,status,admin_id,remarks.strip(),f'Approval: {remarks.strip()}',row['reference_id']))
            else:
                target='APPROVED' if status=='APPROVED' else ('CANCELLED' if status=='REJECTED' else 'PENDING_APPROVAL')
                c.execute('UPDATE project_material_allocations SET status=?, approved_by=CASE WHEN ?=\'APPROVED\' THEN ? ELSE approved_by END, notes=CASE WHEN ?<>\'\' THEN COALESCE(notes || char(10), \'\') || ? ELSE notes END, updated_at=CURRENT_TIMESTAMP WHERE id=?',(target,status,admin_id,remarks.strip(),f'Approval: {remarks.strip()}',row['reference_id']))
            c.execute("INSERT INTO audit_logs (user_id, action, entity_type, entity_id, new_values) VALUES (?, ?, 'APPROVAL', ?, ?)",(admin_id,f'APPROVAL_{status}',approval_id,remarks.strip() or None))
        return next(x for x in self.list_queue('ALL') if x.id == approval_id) if self.list_queue('ALL') else Approval(approval_id,row['request_type'],row['reference_id'],status,row['requested_by'],'',row['requested_at'],remarks,'')
