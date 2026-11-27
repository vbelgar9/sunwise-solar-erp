from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, PrimaryPushButton, StrongBodyLabel
from services.audit_service import AuditService
from utils.ui_helpers import style_table
class AuditView(QWidget):
    def __init__(self,user,service:AuditService,parent=None):
        super().__init__(parent); self.service=service; root=QVBoxLayout(self); root.addWidget(StrongBodyLabel('Audit Trail')); root.addWidget(BodyLabel('Search user actions, approvals, stock changes and document events.'))
        bar=QHBoxLayout(); self.search=QLineEdit(); self.search.setPlaceholderText('Search action, entity, username or details'); self.refresh_btn=PrimaryPushButton('Refresh'); bar.addWidget(self.search,1); bar.addWidget(self.refresh_btn); root.addLayout(bar)
        self.table=QTableWidget(0,8); self.table.setHorizontalHeaderLabels(['Date','Action','Entity','Entity ID','User','Old Values','New Values','Machine']); self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); style_table(self.table); root.addWidget(self.table); self.refresh_btn.clicked.connect(self.load); self.search.returnPressed.connect(self.load); self.load()
    def load(self):
        rows=self.service.list(self.search.text()); self.table.setRowCount(0)
        for row in rows:
            index=self.table.rowCount(); self.table.insertRow(index)
            values=(row['created_at'],row['action'],row['entity_type'],row['entity_id'],row['username'],row['old_values'],row['new_values'],row['ip_or_machine'])
            for col,value in enumerate(values): self.table.setItem(index,col,QTableWidgetItem('' if value is None else str(value)))
