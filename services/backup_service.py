"""SQLite online backup and validated restore operations."""
from __future__ import annotations
import sqlite3
from datetime import datetime
from pathlib import Path
from config.settings import BACKUP_DIR, DATABASE_PATH
class BackupService:
    def __init__(self,database_path:Path=DATABASE_PATH,backup_dir:Path=BACKUP_DIR): self.database_path=Path(database_path); self.backup_dir=Path(backup_dir)
    def backup(self)->Path:
        self.backup_dir.mkdir(parents=True,exist_ok=True); target=self.backup_dir/f'inventory_backup_{datetime.now():%Y%m%d_%H%M%S}.db'
        with sqlite3.connect(self.database_path) as source, sqlite3.connect(target) as destination: source.backup(destination)
        return target
    def restore(self,source_path:Path)->Path:
        source=Path(source_path).resolve()
        if not source.is_file(): raise FileNotFoundError('Backup file not found')
        if source == self.database_path.resolve(): raise ValueError('Source backup must be different from the live database')
        with sqlite3.connect(source) as check:
            check.execute('PRAGMA integrity_check');
            if check.execute('PRAGMA integrity_check').fetchone()[0] != 'ok': raise ValueError('Backup failed SQLite integrity validation')
        temp=self.database_path.with_suffix('.restore.tmp')
        if temp.exists(): temp.unlink()
        with sqlite3.connect(source) as src, sqlite3.connect(temp) as dst: src.backup(dst)
        with sqlite3.connect(temp) as check:
            if check.execute('PRAGMA integrity_check').fetchone()[0] != 'ok': raise ValueError('Restored database failed integrity validation')
        temp.replace(self.database_path); return self.database_path
