"""Supplier master-data and purchase-history view."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CheckBox,
    FluentIcon as FIF,
    LineEdit,
    PrimaryPushButton,
    PushButton,
    StrongBodyLabel,
    SubtitleLabel,
)

from config.settings import THEME
from models.supplier import Supplier
from models.user import User
from services.supplier_service import SupplierService
from utils.ui_helpers import style_table


class SupplierDialog(QDialog):
    """Form for creating or editing a supplier."""

    def __init__(self, supplier: Supplier | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Supplier" if supplier else "Add Supplier")
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.code_edit = LineEdit(self)
        self.name_edit = LineEdit(self)
        self.contact_edit = LineEdit(self)
        self.phone_edit = LineEdit(self)
        self.email_edit = LineEdit(self)
        self.address_edit = QPlainTextEdit(self)
        self.address_edit.setMaximumHeight(75)
        self.tax_id_edit = LineEdit(self)

        self.code_edit.setPlaceholderText("Example: SUP-001")
        self.name_edit.setPlaceholderText("Supplier legal/business name")
        self.email_edit.setPlaceholderText("supplier@example.com")

        form.addRow("Supplier Code", self.code_edit)
        form.addRow("Supplier Name", self.name_edit)
        form.addRow("Contact Person", self.contact_edit)
        form.addRow("Phone", self.phone_edit)
        form.addRow("Email", self.email_edit)
        form.addRow("Address", self.address_edit)
        form.addRow("Tax ID", self.tax_id_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if supplier is not None:
            self.code_edit.setText(supplier.supplier_code)
            self.name_edit.setText(supplier.supplier_name)
            self.contact_edit.setText(supplier.contact_person or "")
            self.phone_edit.setText(supplier.phone or "")
            self.email_edit.setText(supplier.email or "")
            self.address_edit.setPlainText(supplier.address or "")
            self.tax_id_edit.setText(supplier.tax_id or "")

    def values(self) -> tuple[str, str, str, str, str, str, str]:
        return (
            self.code_edit.text(),
            self.name_edit.text(),
            self.contact_edit.text(),
            self.phone_edit.text(),
            self.email_edit.text(),
            self.address_edit.toPlainText(),
            self.tax_id_edit.text(),
        )


class SupplierView(QWidget):
    """Supplier management screen with a purchase-history detail panel."""

    data_changed = Signal()

    def __init__(
        self,
        user: User,
        supplier_service: SupplierService | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.user = user
        self.supplier_service = supplier_service or SupplierService()
        self.suppliers: list[Supplier] = []
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 24)
        layout.setSpacing(12)

        heading = QHBoxLayout()
        heading_box = QVBoxLayout()
        heading_box.addWidget(SubtitleLabel("Suppliers", self))
        heading_box.addWidget(BodyLabel("Maintain supplier contacts and review purchase history", self))
        heading.addLayout(heading_box)
        heading.addStretch(1)
        self.add_button = PrimaryPushButton("Add Supplier", self, FIF.ADD)
        self.add_button.clicked.connect(self._add_supplier)
        heading.addWidget(self.add_button)
        self.edit_button = PushButton("Edit", self, FIF.EDIT)
        self.edit_button.clicked.connect(self._edit_supplier)
        heading.addWidget(self.edit_button)
        self.archive_button = PushButton("Archive", self, FIF.DELETE)
        self.archive_button.clicked.connect(self._archive_supplier)
        heading.addWidget(self.archive_button)
        layout.addLayout(heading)

        filters = QHBoxLayout()
        self.search_edit = LineEdit(self)
        self.search_edit.setPlaceholderText("Search supplier code, name, contact, or email")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self.refresh)
        filters.addWidget(self.search_edit, 1)
        self.show_archived = CheckBox("Show archived", self)
        self.show_archived.stateChanged.connect(self.refresh)
        filters.addWidget(self.show_archived)
        layout.addLayout(filters)

        split = QHBoxLayout()
        split.setSpacing(14)
        split.addWidget(self._build_supplier_table(), 3)
        split.addWidget(self._build_history_panel(), 2)
        layout.addLayout(split, 1)

        self.summary_label = BodyLabel("", self)
        layout.addWidget(self.summary_label)
        self._update_action_state()

    def _build_supplier_table(self) -> QTableWidget:
        self.table = QTableWidget(self)
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(
            ["Code", "Supplier Name", "Contact", "Phone", "Email", "Status"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        style_table(self.table)
        self.table.itemSelectionChanged.connect(self._supplier_selected)
        return self.table

    def _build_history_panel(self) -> QWidget:
        panel = QWidget(self)
        panel.setObjectName("supplierHistoryPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)
        layout.addWidget(StrongBodyLabel("Purchase History", panel))
        self.history_supplier_label = BodyLabel("Select a supplier to view purchase orders", panel)
        self.history_supplier_label.setWordWrap(True)
        layout.addWidget(self.history_supplier_label)
        self.history_list = QListWidget(panel)
        self.history_list.setAlternatingRowColors(True)
        layout.addWidget(self.history_list, 1)
        return panel

    def refresh(self) -> None:
        self.suppliers = self.supplier_service.list_suppliers(
            self.search_edit.text(),
            active_only=not self.show_archived.isChecked(),
        )
        self.table.setRowCount(len(self.suppliers))
        for row_index, supplier in enumerate(self.suppliers):
            values = (
                supplier.supplier_code,
                supplier.supplier_name,
                supplier.contact_person or "—",
                supplier.phone or "—",
                supplier.email or "—",
                "ACTIVE" if supplier.is_active else "ARCHIVED",
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setData(Qt.ItemDataRole.UserRole, supplier.id)
                self.table.setItem(row_index, column, cell)
        self.table.resizeColumnsToContents()
        self.summary_label.setText(f"{len(self.suppliers):,} supplier(s) shown")
        self._update_action_state()

    def _selected_supplier(self) -> Supplier | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.suppliers):
            return None
        supplier_id = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        return next((supplier for supplier in self.suppliers if supplier.id == supplier_id), None)

    def _supplier_selected(self) -> None:
        supplier = self._selected_supplier()
        self._update_action_state()
        self.history_list.clear()
        if supplier is None:
            self.history_supplier_label.setText("Select a supplier to view purchase orders")
            return
        self.history_supplier_label.setText(f"{supplier.supplier_code} — {supplier.supplier_name}")
        history = self.supplier_service.purchase_history(supplier.id)
        if not history:
            self.history_list.addItem(QListWidgetItem("No purchase orders recorded"))
            return
        for purchase in history:
            label = (
                f"{purchase.po_number} · {purchase.status}\n"
                f"{purchase.order_date} · {purchase.item_count} item line(s) · ₱{purchase.total_amount:,.2f}"
            )
            self.history_list.addItem(QListWidgetItem(label))

    def _update_action_state(self) -> None:
        supplier = self._selected_supplier()
        enabled = supplier is not None and supplier.is_active
        self.edit_button.setEnabled(enabled)
        self.archive_button.setEnabled(enabled)

    def _add_supplier(self) -> None:
        dialog = SupplierDialog(parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.supplier_service.add_supplier(*dialog.values())
        except Exception as error:
            self._show_error(error)
            return
        self.refresh()
        self.data_changed.emit()

    def _edit_supplier(self) -> None:
        supplier = self._selected_supplier()
        if supplier is None:
            return
        dialog = SupplierDialog(supplier, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.supplier_service.edit_supplier(supplier.id, *dialog.values())
        except Exception as error:
            self._show_error(error)
            return
        self.refresh()
        self.data_changed.emit()

    def _archive_supplier(self) -> None:
        supplier = self._selected_supplier()
        if supplier is None:
            return
        answer = QMessageBox.question(
            self,
            "Archive Supplier",
            f"Archive {supplier.supplier_code} — {supplier.supplier_name}? Existing purchase history will be retained.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.supplier_service.archive_supplier(supplier.id)
        except Exception as error:
            self._show_error(error)
            return
        self.refresh()
        self.data_changed.emit()

    def _show_error(self, error: Exception) -> None:
        QMessageBox.warning(self, "Supplier Operation", str(error))
