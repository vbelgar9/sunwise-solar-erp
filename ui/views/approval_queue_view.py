"""Central approval queue with approve, reject and return actions."""
from PySide6.QtWidgets import QInputDialog, QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QHBoxLayout, QWidget
from qfluentwidgets import BodyLabel, PrimaryPushButton, PushButton, StrongBodyLabel
from models.user import User
from services.approval_service import ApprovalService
from utils.ui_helpers import style_table
class ApprovalQueueView(QWidget):
    def __init__(self,user:User,service:ApprovalService,parent=None):
        super().__init__(parent); self.user=user; self.service=service; self.current_id=None
        root=QVBoxLayout(self); root.addWidget(StrongBodyLabel('Centralized Approval Queue')); root.addWidget(BodyLabel('Review purchase orders and material allocations in one queue.'))
        bar=QHBoxLayout(); self.approve=PrimaryPushButton('Approve'); self.reject=PushButton('Reject'); self.return_btn=PushButton('Return for Revision')
        for b in (self.approve,self.reject,self.return_btn): bar.addWidget(b)
        bar.addStretch(); root.addLayout(bar)
        self.table=QTableWidget(0,7); self.table.setHorizontalHeaderLabels(['Type','Reference','Requester','Status','Requested At','Remarks','ID']); self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows); self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); style_table(self.table); self.table.itemSelectionChanged.connect(self._select); root.addWidget(self.table)
        self.approve.clicked.connect(lambda:self._decide('approve')); self.reject.clicked.connect(lambda:self._decide('reject')); self.return_btn.clicked.connect(lambda:self._decide('return')); self.refresh()
    def refresh(self):
        self.table.setRowCount(0)
        for a in self.service.queue('PENDING'):
            r=self.table.rowCount(); self.table.insertRow(r)
            for col,val in enumerate((a.request_type,a.reference_number,a.requester_name,a.status,a.requested_at,a.decision_remarks or '',a.id)): self.table.setItem(r,col,QTableWidgetItem(str(val)))
        self._select()
    def _select(self):
        rows=self.table.selectedItems(); self.current_id=int(rows[0].text()) if rows else None; enabled=self.current_id is not None
        for b in (self.approve,self.reject,self.return_btn): b.setEnabled(enabled)
    def _decide(self,action):
        if not self.current_id:return
        remarks=''
        if action!='approve':
            remarks,ok=QInputDialog.getText(self,'Decision remarks','Remarks (required):')
            if not ok:return
        try:
            getattr(self.service, {'approve':'approve','reject':'reject','return':'return_for_revision'}[action])(self.current_id,self.user,remarks); self.refresh()
        except Exception as exc: QMessageBox.critical(self,'Approval Queue',str(exc))
