"""Inventory master-data and stock transaction view."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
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
from models.inventory import InventoryFilters, InventoryItem
from models.user import User
from services.inventory_service import InventoryService
from utils.ui_helpers import style_table


class InventoryItemDialog(QDialog):
    """Add/edit form for an inventory item."""

    def __init__(
        self,
        categories: list[tuple[int, str]],
        item: InventoryItem | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.item = item
        self.setWindowTitle("Edit Inventory Item" if item else "Add Inventory Item")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.code_edit = LineEdit(self)
        self.name_edit = LineEdit(self)
        self.description_edit = QPlainTextEdit(self)
        self.description_edit.setMaximumHeight(76)
        self.category_combo = QComboBox(self)
        self.category_combo.addItem("Uncategorized", None)
        for category_id, name in categories:
            self.category_combo.addItem(name, category_id)
        self.uom_edit = LineEdit(self)
        self.reorder_spin = QSpinBox(self)
        self.reorder_spin.setRange(0, 2_147_483_647)

        self.code_edit.setPlaceholderText("Example: SP-001")
        self.name_edit.setPlaceholderText("Example: SOLAR PANEL")
        self.uom_edit.setPlaceholderText("PCS, M, PAIR, etc.")

        form.addRow("Item Code", self.code_edit)
        form.addRow("Item Name", self.name_edit)
        form.addRow("Description", self.description_edit)
        form.addRow("Category", self.category_combo)
        form.addRow("Unit of Measure", self.uom_edit)
        form.addRow("Reorder Level", self.reorder_spin)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if item is not None:
            self.code_edit.setText(item.item_code)
            self.name_edit.setText(item.item_name)
            self.description_edit.setPlainText(item.description or "")
            self.uom_edit.setText(item.unit_of_measure)
            self.reorder_spin.setValue(item.reorder_level)
            category_index = self.category_combo.findData(item.category_id)
            if category_index >= 0:
                self.category_combo.setCurrentIndex(category_index)

    def values(self) -> tuple[str, str, str, int | None, str, int]:
        return (
            self.code_edit.text(),
            self.name_edit.text(),
            self.description_edit.toPlainText(),
            self.category_combo.currentData(),
            self.uom_edit.text(),
            self.reorder_spin.value(),
        )


class StockTransactionDialog(QDialog):
    """Quantity/reason form for stock-in, request, and adjustment actions."""

    def __init__(self, title: str, quantity_label: str, allow_negative: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.quantity_spin = QSpinBox(self)
        self.quantity_spin.setRange(-2_147_483_647 if allow_negative else 1, 2_147_483_647)
        self.quantity_spin.setValue(1)
        self.remarks_edit = QPlainTextEdit(self)
        self.remarks_edit.setPlaceholderText("Enter a reason or reference")
        self.remarks_edit.setMaximumHeight(90)
        form.addRow(quantity_label, self.quantity_spin)
        form.addRow("Remarks", self.remarks_edit)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def quantity(self) -> int:
        return self.quantity_spin.value()

    @property
    def remarks(self) -> str:
        return self.remarks_edit.toPlainText()


class InventoryView(QWidget):
    """Inventory table with item maintenance and stock operations."""

    data_changed = Signal()

    def __init__(
        self,
        user: User,
        inventory_service: InventoryService | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.user = user
        self.inventory_service = inventory_service or InventoryService()
        self.items: list[InventoryItem] = []
        self._build_ui()
        self._load_categories()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 24)
        layout.setSpacing(12)

        heading = QHBoxLayout()
        heading_box = QVBoxLayout()
        heading_box.addWidget(SubtitleLabel("Inventory", self))
        heading_box.addWidget(BodyLabel("Manage solar materials, stock balances, and reservations", self))
        heading.addLayout(heading_box)
        heading.addStretch(1)
        self.add_button = PrimaryPushButton("Add Item", self, FIF.ADD)
        self.add_button.clicked.connect(self._add_item)
        heading.addWidget(self.add_button)
        self.edit_button = PushButton("Edit", self, FIF.EDIT)
        self.edit_button.clicked.connect(self._edit_item)
        heading.addWidget(self.edit_button)
        self.archive_button = PushButton("Archive", self, FIF.DELETE)
        self.archive_button.clicked.connect(self._archive_item)
        heading.addWidget(self.archive_button)
        layout.addLayout(heading)

        filters = QHBoxLayout()
        self.search_edit = LineEdit(self)
        self.search_edit.setPlaceholderText("Search code, item name, or description")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self.refresh)
        filters.addWidget(self.search_edit, 1)

        self.category_combo = QComboBox(self)
        self.category_combo.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.category_combo)

        self.status_combo = QComboBox(self)
        self.status_combo.addItem("All Stock", "ALL")
        self.status_combo.addItem("In Stock", "IN_STOCK")
        self.status_combo.addItem("Low Stock", "LOW_STOCK")
        self.status_combo.addItem("Out of Stock", "OUT_OF_STOCK")
        self.status_combo.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.status_combo)

        self.show_archived = CheckBox("Show archived", self)
        self.show_archived.stateChanged.connect(self.refresh)
        filters.addWidget(self.show_archived)
        layout.addLayout(filters)

        actions = QHBoxLayout()
        actions.addWidget(StrongBodyLabel("Stock Actions", self))
        actions.addStretch(1)
        self.stock_in_button = PushButton("Stock In", self, FIF.ADD)
        self.stock_in_button.clicked.connect(self._stock_in)
        actions.addWidget(self.stock_in_button)
        self.stock_out_button = PushButton("Stock Out Request", self, FIF.SEND)
        self.stock_out_button.clicked.connect(self._stock_out_request)
        actions.addWidget(self.stock_out_button)
        self.adjust_button = PushButton("Inventory Adjustment", self, FIF.EDIT)
        self.adjust_button.clicked.connect(self._adjust_stock)
        actions.addWidget(self.adjust_button)
        layout.addLayout(actions)

        self.table = QTableWidget(self)
        self.table.setColumnCount(9)
        self.table.setHorizontalHeaderLabels(
            ["Code", "Item", "Category", "UOM", "Physical", "Reserved", "Available", "Reorder", "Status"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        style_table(self.table)
        self.table.itemSelectionChanged.connect(self._update_action_state)
        layout.addWidget(self.table, 1)

        self.summary_label = BodyLabel("", self)
        layout.addWidget(self.summary_label)
        self._update_action_state()

    def _load_categories(self) -> None:
        self.category_combo.blockSignals(True)
        self.category_combo.clear()
        self.category_combo.addItem("All Categories", None)
        for category_id, name in self.inventory_service.categories():
            self.category_combo.addItem(name, category_id)
        self.category_combo.blockSignals(False)

    def refresh(self) -> None:
        filters = InventoryFilters(
            search=self.search_edit.text(),
            category_id=self.category_combo.currentData(),
            stock_status=str(self.status_combo.currentData()),
            active_only=not self.show_archived.isChecked(),
        )
        self.items = self.inventory_service.list_items(filters)
        self.table.setRowCount(len(self.items))
        for row_index, item in enumerate(self.items):
            values = (
                item.item_code,
                item.item_name,
                item.category_name or "Uncategorized",
                item.unit_of_measure,
                f"{item.physical_stock:,}",
                f"{item.reserved_stock:,}",
                f"{item.available_stock:,}",
                f"{item.reorder_level:,}",
                self._stock_status(item),
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setData(Qt.ItemDataRole.UserRole, item.id)
                self.table.setItem(row_index, column, cell)
        self.table.resizeColumnsToContents()
        self.summary_label.setText(f"{len(self.items):,} item(s) shown")
        self._update_action_state()

    @staticmethod
    def _stock_status(item: InventoryItem) -> str:
        if not item.is_active:
            return "ARCHIVED"
        if item.available_stock == 0:
            return "OUT OF STOCK"
        if item.available_stock <= item.reorder_level:
            return "LOW STOCK"
        return "IN STOCK"

    def _selected_item(self) -> InventoryItem | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.items):
            return None
        item_id = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        return next((item for item in self.items if item.id == item_id), None)

    def _update_action_state(self) -> None:
        item = self._selected_item()
        enabled = item is not None and item.is_active
        self.edit_button.setEnabled(enabled)
        self.archive_button.setEnabled(enabled)
        self.stock_in_button.setEnabled(enabled)
        self.stock_out_button.setEnabled(enabled)
        self.adjust_button.setEnabled(enabled)

    def _add_item(self) -> None:
        dialog = InventoryItemDialog(self.inventory_service.categories(), parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.inventory_service.add_item(*dialog.values())
        except Exception as error:
            self._show_error(error)
            return
        self.refresh()
        self.data_changed.emit()

    def _edit_item(self) -> None:
        item = self._selected_item()
        if item is None:
            return
        dialog = InventoryItemDialog(self.inventory_service.categories(), item, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.inventory_service.edit_item(item.id, *dialog.values())
        except Exception as error:
            self._show_error(error)
            return
        self.refresh()
        self.data_changed.emit()

    def _archive_item(self) -> None:
        item = self._selected_item()
        if item is None:
            return
        answer = QMessageBox.question(
            self,
            "Archive Item",
            f"Archive {item.item_code} - {item.item_name}? It will be hidden from active inventory.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.inventory_service.archive_item(item.id)
        except Exception as error:
            self._show_error(error)
            return
        self.refresh()
        self.data_changed.emit()

    def _stock_in(self) -> None:
        item = self._selected_item()
        if item is None:
            return
        dialog = StockTransactionDialog("Stock In", "Quantity", parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.inventory_service.stock_in(item.id, dialog.quantity, self.user.id, dialog.remarks)
        except Exception as error:
            self._show_error(error)
            return
        self.refresh()
        self.data_changed.emit()

    def _stock_out_request(self) -> None:
        item = self._selected_item()
        if item is None:
            return
        dialog = StockTransactionDialog("Stock Out Request", "Requested Quantity", parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            request = self.inventory_service.request_stock_out(
                item.id, dialog.quantity, self.user.id, dialog.remarks
            )
        except Exception as error:
            self._show_error(error)
            return
        QMessageBox.information(self, "Request Created", f"Created {request.request_number}.")
        self.refresh()
        self.data_changed.emit()

    def _adjust_stock(self) -> None:
        item = self._selected_item()
        if item is None:
            return
        dialog = StockTransactionDialog(
            "Inventory Adjustment",
            "Quantity (+ in / - out)",
            allow_negative=True,
            parent=self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.inventory_service.adjust_stock(item.id, dialog.quantity, self.user.id, dialog.remarks)
        except Exception as error:
            self._show_error(error)
            return
        self.refresh()
        self.data_changed.emit()

    def _show_error(self, error: Exception) -> None:
        QMessageBox.warning(self, "Inventory Operation", str(error))
