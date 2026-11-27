"""Audit trail query repository."""
from __future__ import annotations
import sqlite3
from pathlib import Path
from config.settings import DATABASE_PATH
class AuditRepository:
    def __init__(self,database_path:Path=DATABASE_PATH): self.database_path=Path(database_path)
    def list(self,search:str='',limit:int=500):
        with sqlite3.connect(self.database_path) as c:
            c.row_factory=sqlite3.Row
            term=f'%{search.strip()}%'
            return c.execute("""SELECT a.created_at,a.action,a.entity_type,a.entity_id,COALESCE(u.username,'SYSTEM') AS username,a.old_values,a.new_values,a.ip_or_machine
                FROM audit_logs a LEFT JOIN users u ON u.id=a.user_id
                WHERE ?='' OR a.action LIKE ? OR a.entity_type LIKE ? OR COALESCE(u.username,'') LIKE ? OR COALESCE(a.new_values,'') LIKE ?
                ORDER BY a.created_at DESC,a.id DESC LIMIT ?""",(search.strip(),term,term,term,term,limit)).fetchall()
