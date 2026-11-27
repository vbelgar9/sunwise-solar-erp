"""Project material allocation page."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, PrimaryPushButton, PushButton, StrongBodyLabel

from models.user import User, UserRole
from services.project_allocation_service import ProjectAllocationService
from utils.ui_helpers import style_table


class AllocationDialog(QDialog):
    def __init__(self, service: ProjectAllocationService, parent=None):
        super().__init__(parent); self.service = service; self.setWindowTitle('New Project Material Allocation')
        form = QFormLayout(self); self.project = QComboBox(); self.item = QComboBox()
        for p in service.projects(): self.project.addItem(f'{p.project_code} - {p.project_name}', p.id)
        from repositories.inventory_repo import InventoryRepository
        for i in InventoryRepository().list_items(): self.item.addItem(f'{i.item_code} - {i.item_name} ({i.available_stock} available)', i.id)
        self.quantity = QSpinBox(); self.quantity.setRange(1, 1000000); self.price = QDoubleSpinBox(); self.price.setRange(0, 100000000); self.price.setDecimals(2); self.notes = QLineEdit()
        form.addRow('Project', self.project); form.addRow('Material', self.item); form.addRow('Quantity', self.quantity); form.addRow('Unit price', self.price); form.addRow('Notes', self.notes)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); form.addRow(buttons)

    def values(self): return self.project.currentData(), self.item.currentData(), self.quantity.value(), self.price.value(), self.notes.text()


class ProjectAllocationView(QWidget):
    refreshed = Signal()
    def __init__(self, user: User, service: ProjectAllocationService, parent=None):
        super().__init__(parent); self.user = user; self.service = service; self.current_id = None
        root = QVBoxLayout(self); root.setContentsMargins(24, 20, 24, 20)
        root.addWidget(StrongBodyLabel('Project Material Allocation'))
        root.addWidget(BodyLabel('Reserve materials first. Physical stock changes only when an OR is generated.'))
        actions = QHBoxLayout(); self.add_btn = PrimaryPushButton('New Allocation'); self.submit_btn = PushButton('Submit'); self.approve_btn = PushButton('Approve'); self.reserve_btn = PushButton('Reserve Materials'); self.quote_btn = PushButton('Generate Quotation PDF'); self.or_btn = PrimaryPushButton('Generate OR + PDF')
        for b in (self.add_btn, self.submit_btn, self.approve_btn, self.reserve_btn, self.quote_btn, self.or_btn): actions.addWidget(b)
        actions.addStretch(); root.addLayout(actions)
        self.table = QTableWidget(0, 7); self.table.setHorizontalHeaderLabels(['Allocation', 'Project', 'Customer', 'Status', 'Items', 'Amount', 'Date']); self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows); self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); style_table(self.table); self.table.itemSelectionChanged.connect(self._selected)
        root.addWidget(self.table, 2); root.addWidget(QLabel('Allocation materials'))
        self.lines = QTableWidget(0, 6); self.lines.setHorizontalHeaderLabels(['Code', 'Material', 'Requested', 'Reserved', 'Issued', 'Unit Price']); self.lines.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); style_table(self.lines); root.addWidget(self.lines, 1)
        self.add_btn.clicked.connect(self._create); self.submit_btn.clicked.connect(lambda: self._run('submit')); self.approve_btn.clicked.connect(lambda: self._run('approve')); self.reserve_btn.clicked.connect(lambda: self._run('reserve')); self.quote_btn.clicked.connect(lambda: self._run('quote')); self.or_btn.clicked.connect(lambda: self._run('or'))
        self.refresh()

    def refresh(self):
        rows = self.service.list_allocations(); self.table.setRowCount(0)
        for a in rows:
            r = self.table.rowCount(); self.table.insertRow(r)
            for col, value in enumerate((a.allocation_number, f'{a.project_code} - {a.project_name}', a.customer_name, a.status, a.item_count, f'{a.total_amount:,.2f}', a.allocation_date)):
                self.table.setItem(r, col, QTableWidgetItem(str(value)))
            self.table.item(r, 0).setData(Qt.ItemDataRole.UserRole, a.id)
        self.lines.setRowCount(0); self._update_buttons()

    def _selected(self):
        items = self.table.selectedItems(); self.current_id = items[0].data(Qt.ItemDataRole.UserRole) if items else None; self.lines.setRowCount(0)
        if self.current_id:
            for line in self.service.items(self.current_id):
                r = self.lines.rowCount(); self.lines.insertRow(r)
                for col, value in enumerate((line.item_code, line.item_name, line.requested_quantity, line.reserved_quantity, line.issued_quantity, f'{line.unit_price:,.2f}')): self.lines.setItem(r, col, QTableWidgetItem(str(value)))
        self._update_buttons()

    def _update_buttons(self):
        enabled = self.current_id is not None; admin = self.user.role == UserRole.SUPER_ADMIN
        for b in (self.submit_btn, self.reserve_btn, self.quote_btn): b.setEnabled(enabled)
        self.approve_btn.setEnabled(enabled and admin); self.or_btn.setEnabled(enabled and admin)

    def _create(self):
        dialog = AllocationDialog(self.service, self)
        if dialog.exec() != QDialog.DialogCode.Accepted: return
        try:
            project, item, quantity, price, notes = dialog.values(); self.service.create(project, item, quantity, price, self.user, notes); self.refresh()
        except Exception as exc: QMessageBox.critical(self, 'Allocation', str(exc))

    def _run(self, action):
        if not self.current_id: return
        try:
            if action == 'submit': self.service.submit(self.current_id, self.user); message = 'Allocation submitted for approval.'
            elif action == 'approve': self.service.approve(self.current_id, self.user); message = 'Allocation approved.'
            elif action == 'reserve': self.service.reserve(self.current_id, self.user); message = 'Reserved stock increased; physical stock was unchanged.'
            elif action == 'quote': _, path = self.service.generate_quotation(self.current_id, self.user); message = f'Quotation PDF created:\n{path}'
            else: _, path = self.service.generate_or(self.current_id, self.user); message = f'OR generated and stock deducted. PDF created:\n{path}'
            QMessageBox.information(self, 'Project Allocation', message); self.refresh()
        except Exception as exc: QMessageBox.critical(self, 'Project Allocation', str(exc))
