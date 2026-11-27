"""Calendar scheduling persistence."""
from __future__ import annotations
import sqlite3
from pathlib import Path
from config.settings import DATABASE_PATH
from models.approval import InstallationSchedule
class SchedulingRepository:
    def __init__(self,database_path:Path=DATABASE_PATH): self.database_path=Path(database_path)
    def _connect(self):
        c=sqlite3.connect(self.database_path); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
    def projects(self):
        with self._connect() as c: return c.execute("SELECT id, project_code, project_name FROM projects WHERE status<>'CANCELLED' ORDER BY project_name").fetchall()
    def list(self, year:int, month:int):
        with self._connect() as c: rows=c.execute("""SELECT s.*,p.project_code,p.project_name,p.customer_name FROM installation_schedules s JOIN projects p ON p.id=s.project_id WHERE strftime('%Y-%m',s.scheduled_date)=? ORDER BY s.scheduled_date,s.start_time""",(f'{year:04d}-{month:02d}',)).fetchall()
        return [InstallationSchedule(int(r['id']),int(r['project_id']),r['project_code'],r['project_name'],r['customer_name'],r['scheduled_date'],r['start_time'],r['end_time'],r['crew_name'],r['status'],r['remarks']) for r in rows]
    def save(self, project_id:int,date:str,start:str|None,end:str|None,installer:str, status:str, remarks:str, user_id:int, schedule_id:int|None=None):
        if status not in ('SCHEDULED','IN_PROGRESS','COMPLETED','CANCELLED'): raise ValueError('Invalid installation status')
        with self._connect() as c:
            if schedule_id: c.execute("UPDATE installation_schedules SET project_id=?,scheduled_date=?,start_time=?,end_time=?,crew_name=?,status=?,remarks=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(project_id,date,start,end,installer,status,remarks,schedule_id)); sid=schedule_id
            else: sid=c.execute("INSERT INTO installation_schedules (project_id,scheduled_date,start_time,end_time,crew_name,status,remarks,created_by) VALUES (?,?,?,?,?,?,?,?)",(project_id,date,start,end,installer,status,remarks,user_id)).lastrowid
            c.execute("INSERT INTO audit_logs (user_id, action, entity_type, entity_id, new_values) VALUES (?, 'SCHEDULE_UPDATE', 'INSTALLATION_SCHEDULE', ?, ?)",(user_id,sid,status))
        return sid
