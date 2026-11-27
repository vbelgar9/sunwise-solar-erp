"""Calendar-based installation scheduling view."""
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QCalendarWidget, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLineEdit, QMessageBox, QTableWidget, QTableWidgetItem, QTimeEdit, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, PrimaryPushButton, PushButton, StrongBodyLabel
from models.user import User, UserRole
from services.scheduling_service import SchedulingService
from utils.ui_helpers import style_table
class ScheduleDialog(QDialog):
    def __init__(self,service,date_text,parent=None):
        super().__init__(parent); self.setWindowTitle('Installation Schedule'); form=QFormLayout(self); self.project=QComboBox(); self.installer=QLineEdit(); self.start=QTimeEdit(); self.end=QTimeEdit(); self.status=QComboBox(); self.status.addItem('Scheduled','SCHEDULED'); self.status.addItem('Ongoing','IN_PROGRESS'); self.status.addItem('Completed','COMPLETED'); self.status.addItem('Cancelled','CANCELLED'); self.remarks=QLineEdit()
        for p in service.projects(): self.project.addItem(f'{p[1]} - {p[2]}',p[0])
        form.addRow('Date',BodyLabel(date_text)); form.addRow('Project',self.project); form.addRow('Installer / crew',self.installer); form.addRow('Start',self.start); form.addRow('End',self.end); form.addRow('Status',self.status); form.addRow('Remarks',self.remarks); buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); form.addRow(buttons)
    def values(self): return self.project.currentData(),self.start.time().toString('HH:mm'),self.end.time().toString('HH:mm'),self.installer.text(),self.status.currentData(),self.remarks.text()
class SchedulingView(QWidget):
    def __init__(self,user:User,service:SchedulingService,parent=None):
        super().__init__(parent); self.user=user; self.service=service; root=QVBoxLayout(self); root.addWidget(StrongBodyLabel('Installation Scheduling')); root.addWidget(BodyLabel('Assign installers and track each installation through its calendar timeline.'))
        top=QHBoxLayout(); self.calendar=QCalendarWidget(); self.calendar.setGridVisible(True); top.addWidget(self.calendar,1); right=QVBoxLayout(); self.add_btn=PrimaryPushButton('Schedule Installation'); self.add_btn.setEnabled(user.role==UserRole.SUPER_ADMIN); right.addWidget(self.add_btn); self.table=QTableWidget(0,7); self.table.setHorizontalHeaderLabels(['Date','Project','Customer','Installer','Status','Time','Remarks']); self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); style_table(self.table); right.addWidget(self.table,1); top.addLayout(right,2); root.addLayout(top)
        self.calendar.selectionChanged.connect(self.refresh); self.add_btn.clicked.connect(self.create); self.refresh()
    def refresh(self):
        d=self.calendar.selectedDate(); self.table.setRowCount(0)
        for s in self.service.month(d.year(),d.month()):
            r=self.table.rowCount(); self.table.insertRow(r); vals=(s.scheduled_date,f'{s.project_code} - {s.project_name}',s.customer_name,s.installer or '',s.status,f'{s.start_time or ""} - {s.end_time or ""}',s.remarks or '')
            for col,val in enumerate(vals):self.table.setItem(r,col,QTableWidgetItem(str(val)))
    def create(self):
        date_text=self.calendar.selectedDate().toString('yyyy-MM-dd'); dialog=ScheduleDialog(self.service,date_text,self)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try:
            project_id,start,end,installer,status,remarks=dialog.values()
            self.service.save(project_id,date_text,start,end,installer,status,remarks,self.user); self.refresh()
        except Exception as exc: QMessageBox.critical(self,'Scheduling',str(exc))
