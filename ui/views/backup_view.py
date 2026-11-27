from PySide6.QtWidgets import QFileDialog, QMessageBox, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, PrimaryPushButton, PushButton, StrongBodyLabel
from services.backup_service import BackupService
from models.user import UserRole
class BackupView(QWidget):
    def __init__(self,user,service:BackupService,parent=None):
        super().__init__(parent); self.user=user; self.service=service; root=QVBoxLayout(self); root.addWidget(StrongBodyLabel('Database Backup & Restore')); root.addWidget(BodyLabel('Create a timestamped SQLite backup or restore a validated backup file.'))
        self.backup=PrimaryPushButton('Create Backup Now'); self.restore=PushButton('Restore Backup'); self.restore.setEnabled(user.role==UserRole.SUPER_ADMIN); root.addWidget(self.backup); root.addWidget(self.restore); root.addStretch(); self.backup.clicked.connect(self.create); self.restore.clicked.connect(self.restore_db)
    def create(self):
        try: QMessageBox.information(self,'Database Backup',f'Backup created:\n{self.service.backup()}')
        except Exception as exc: QMessageBox.critical(self,'Database Backup',str(exc))
    def restore_db(self):
        path,_=QFileDialog.getOpenFileName(self,'Select SQLite Backup','','SQLite Database (*.db *.sqlite);;All Files (*.*)')
        if not path:return
        if QMessageBox.question(self,'Confirm Restore','Restore this backup? The current database will be replaced.') != QMessageBox.StandardButton.Yes:return
        try: self.service.restore(path); QMessageBox.information(self,'Database Restore','Database restored successfully. Restart the application to reload all views.')
        except Exception as exc: QMessageBox.critical(self,'Database Restore',str(exc))
