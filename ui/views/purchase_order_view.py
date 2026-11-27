"""Purchase request and purchase order workflow view."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QMessageBox,
    QPlainTextEdit,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    FluentIcon as FIF,
    LineEdit,
    PrimaryPushButton,
    PushButton,
    StrongBodyLabel,
    SubtitleLabel,
)

from config.settings import THEME
from models.purchase_order import PurchaseOrder, PurchaseOrderItem, PurchaseRequest
from models.user import User, UserRole
from repositories.inventory_repo import InventoryRepository
from services.purchase_order_service import PurchaseOrderService
from utils.ui_helpers import style_table
from services.supplier_service import SupplierService


class PurchaseRequestDialog(QDialog):
    def __init__(self, parent: QWidget, inventory_repository: InventoryRepository) -> None:
        super().__init__(parent)
        self.setWindowTitle("Create Purchase Request")
        self.setMinimumWidth(470)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.item_combo = QComboBox(self)
        for item in inventory_repository.list_items():
            self.item_combo.addItem(
                f"{item.item_code} — {item.item_name} ({item.unit_of_measure})",
                item.id,
            )
        self.quantity_spin = QSpinBox(self)
        self.quantity_spin.setRange(1, 2_147_483_647)
        self.quantity_spin.setValue(1)
        self.cost_spin = QDoubleSpinBox(self)
        self.cost_spin.setRange(0, 1_000_000_000)
        self.cost_spin.setDecimals(2)
        self.cost_spin.setPrefix("₱")
        self.notes_edit = QPlainTextEdit(self)
        self.notes_edit.setMaximumHeight(90)
        form.addRow("Item", self.item_combo)
        form.addRow("Quantity", self.quantity_spin)
        form.addRow("Estimated Unit Cost", self.cost_spin)
        form.addRow("Notes", self.notes_edit)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> tuple[int, int, float, str]:
        return (
            int(self.item_combo.currentData()),
            self.quantity_spin.value(),
            self.cost_spin.value(),
            self.notes_edit.toPlainText(),
        )


class ConvertToPoDialog(QDialog):
    def __init__(self, parent: QWidget, supplier_service: SupplierService) -> None:
        super().__init__(parent)
        self.setWindowTitle("Convert Request to Purchase Order")
        self.setMinimumWidth(470)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.supplier_combo = QComboBox(self)
        for supplier in supplier_service.list_suppliers():
            self.supplier_combo.addItem(
                f"{supplier.supplier_code} — {supplier.supplier_name}", supplier.id
            )
        self.delivery_edit = LineEdit(self)
        self.delivery_edit.setPlaceholderText("YYYY-MM-DD (optional)")
        self.notes_edit = QPlainTextEdit(self)
        self.notes_edit.setMaximumHeight(80)
        form.addRow("Supplier", self.supplier_combo)
        form.addRow("Expected Delivery", self.delivery_edit)
        form.addRow("Notes", self.notes_edit)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> tuple[int, str | None, str]:
        delivery = self.delivery_edit.text().strip() or None
        return int(self.supplier_combo.currentData()), delivery, self.notes_edit.toPlainText()


class ReceiveItemDialog(QDialog):
    def __init__(self, item: PurchaseOrderItem, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Receive Purchase Order Item")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.quantity_spin = QSpinBox(self)
        remaining = item.ordered_quantity - item.received_quantity
        self.quantity_spin.setRange(1, remaining)
        self.quantity_spin.setValue(remaining)
        self.remarks_edit = QPlainTextEdit(self)
        self.remarks_edit.setMaximumHeight(80)
        form.addRow("Item", BodyLabel(f"{item.item_code} — {item.item_name}", self))
        form.addRow("Remaining", BodyLabel(str(remaining), self))
        form.addRow("Received Quantity", self.quantity_spin)
        form.addRow("Remarks", self.remarks_edit)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> tuple[int, str]:
        return self.quantity_spin.value(), self.remarks_edit.toPlainText()


class PurchaseOrderView(QWidget):
    """Procurement workflow UI for requests, approvals, POs and receiving."""

    def __init__(
        self,
        user: User,
        purchase_order_service: PurchaseOrderService | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.user = user
        self.service = purchase_order_service or PurchaseOrderService()
        self.inventory_repository = InventoryRepository()
        self.supplier_service = SupplierService()
        self.requests: list[PurchaseRequest] = []
        self.orders: list[PurchaseOrder] = []
        self.order_items: list[PurchaseOrderItem] = []
        self._build_ui()
        self.refresh_requests()
        self.refresh_orders()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 24)
        layout.setSpacing(12)
        heading = QHBoxLayout()
        heading_box = QVBoxLayout()
        heading_box.addWidget(SubtitleLabel("Purchase Orders", self))
        heading_box.addWidget(BodyLabel("Purchase request, approval, PO, and receiving workflow", self))
        heading.addLayout(heading_box)
        heading.addStretch(1)
        layout.addLayout(heading)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_requests_tab(), "Purchase Requests")
        self.tabs.addTab(self._build_orders_tab(), "Purchase Orders")
        layout.addWidget(self.tabs, 1)

    def _build_requests_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        toolbar = QHBoxLayout()
        self.request_status_combo = QComboBox(page)
        self._add_status_options(self.request_status_combo, [
            ("All Requests", "ALL"), ("Draft", "DRAFT"),
            ("Pending Approval", "PENDING_APPROVAL"), ("Approved", "APPROVED"),
            ("Rejected", "REJECTED"), ("Converted to PO", "CONVERTED_TO_PO"),
        ])
        self.request_status_combo.currentIndexChanged.connect(self.refresh_requests)
        toolbar.addWidget(self.request_status_combo)
        toolbar.addStretch(1)
        create = PrimaryPushButton("Create Purchase Request", page, FIF.ADD)
        create.clicked.connect(self._create_request)
        toolbar.addWidget(create)
        self.submit_request_button = PushButton("Submit", page, FIF.SEND)
        self.submit_request_button.clicked.connect(self._submit_request)
        toolbar.addWidget(self.submit_request_button)
        self.approve_request_button = PushButton("Approve", page, FIF.ACCEPT)
        self.approve_request_button.clicked.connect(self._approve_request)
        toolbar.addWidget(self.approve_request_button)
        self.reject_request_button = PushButton("Reject", page, FIF.CANCEL)
        self.reject_request_button.clicked.connect(self._reject_request)
        toolbar.addWidget(self.reject_request_button)
        self.convert_button = PushButton("Create PO", page, FIF.DOCUMENT)
        self.convert_button.clicked.connect(self._convert_request)
        toolbar.addWidget(self.convert_button)
        layout.addLayout(toolbar)

        self.request_table = QTableWidget(page)
        self.request_table.setColumnCount(7)
        self.request_table.setHorizontalHeaderLabels(
            ["Request #", "Status", "Requester", "Items", "Estimated Total", "Created", "Notes"]
        )
        self._configure_table(self.request_table)
        self.request_table.itemSelectionChanged.connect(self._update_request_actions)
        layout.addWidget(self.request_table, 1)
        return page

    def _build_orders_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        toolbar = QHBoxLayout()
        self.order_status_combo = QComboBox(page)
        self._add_status_options(self.order_status_combo, [
            ("All POs", "ALL"), ("Draft", "DRAFT"),
            ("Pending Approval", "PENDING_APPROVAL"), ("Approved", "APPROVED"),
            ("Received", "CONFIRMED"),
        ])
        self.order_status_combo.currentIndexChanged.connect(self.refresh_orders)
        toolbar.addWidget(self.order_status_combo)
        toolbar.addStretch(1)
        self.submit_order_button = PushButton("Submit PO", page, FIF.SEND)
        self.submit_order_button.clicked.connect(self._submit_order)
        toolbar.addWidget(self.submit_order_button)
        self.approve_order_button = PushButton("Approve PO", page, FIF.ACCEPT)
        self.approve_order_button.clicked.connect(self._approve_order)
        toolbar.addWidget(self.approve_order_button)
        self.receive_button = PrimaryPushButton("Receive Item", page, FIF.ADD)
        self.receive_button.clicked.connect(self._receive_item)
        toolbar.addWidget(self.receive_button)
        layout.addLayout(toolbar)

        self.order_table = QTableWidget(page)
        self.order_table.setColumnCount(8)
        self.order_table.setHorizontalHeaderLabels(
            ["PO #", "Request #", "Supplier", "Status", "Order Date", "Items", "Received Lines", "Total"]
        )
        self._configure_table(self.order_table)
        self.order_table.itemSelectionChanged.connect(self._order_selected)
        layout.addWidget(self.order_table, 1)

        layout.addWidget(StrongBodyLabel("Selected PO Items", page))
        self.order_item_table = QTableWidget(page)
        self.order_item_table.setColumnCount(6)
        self.order_item_table.setHorizontalHeaderLabels(
            ["Code", "Item", "Ordered", "Received", "Remaining", "Unit Cost"]
        )
        self._configure_table(self.order_item_table)
        self.order_item_table.setMaximumHeight(190)
        layout.addWidget(self.order_item_table)
        return page

    @staticmethod
    def _add_status_options(combo: QComboBox, options: list[tuple[str, str]]) -> None:
        for label, value in options:
            combo.addItem(label, value)

    @staticmethod
    def _configure_table(table: QTableWidget) -> None:
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(True)
        style_table(table)

    def refresh_requests(self) -> None:
        self.requests = self.service.list_requests(str(self.request_status_combo.currentData()))
        self.request_table.setRowCount(len(self.requests))
        for row, request in enumerate(self.requests):
            values = (
                request.request_number, request.status, request.requester_name,
                str(request.item_count), f"₱{request.total_estimated:,.2f}",
                request.created_at, request.notes or "—",
            )
            self._fill_row(self.request_table, row, values, request.id)
        self.request_table.resizeColumnsToContents()
        self._update_request_actions()

    def refresh_orders(self) -> None:
        self.orders = self.service.list_orders(str(self.order_status_combo.currentData()))
        self.order_table.setRowCount(len(self.orders))
        for row, order in enumerate(self.orders):
            values = (
                order.po_number, order.purchase_request_number or "—", order.supplier_name,
                order.status, order.order_date, str(order.item_count),
                str(order.received_lines), f"₱{order.total_amount:,.2f}",
            )
            self._fill_row(self.order_table, row, values, order.id)
        self.order_table.resizeColumnsToContents()
        self._update_order_actions()

    @staticmethod
    def _fill_row(table: QTableWidget, row: int, values: tuple[str, ...], record_id: int) -> None:
        for column, value in enumerate(values):
            cell = QTableWidgetItem(value)
            cell.setData(Qt.ItemDataRole.UserRole, record_id)
            table.setItem(row, column, cell)

    def _selected_request(self) -> PurchaseRequest | None:
        row = self.request_table.currentRow()
        if row < 0 or row >= len(self.requests):
            return None
        record_id = self.request_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        return next((request for request in self.requests if request.id == record_id), None)

    def _selected_order(self) -> PurchaseOrder | None:
        row = self.order_table.currentRow()
        if row < 0 or row >= len(self.orders):
            return None
        record_id = self.order_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        return next((order for order in self.orders if order.id == record_id), None)

    def _update_request_actions(self) -> None:
        request = self._selected_request()
        self.submit_request_button.setEnabled(request is not None and request.status == "DRAFT")
        admin = self.user.role == UserRole.SUPER_ADMIN
        self.approve_request_button.setEnabled(admin and request is not None and request.status == "PENDING_APPROVAL")
        self.reject_request_button.setEnabled(admin and request is not None and request.status == "PENDING_APPROVAL")
        self.convert_button.setEnabled(admin and request is not None and request.status == "APPROVED")

    def _update_order_actions(self) -> None:
        order = self._selected_order()
        admin = self.user.role == UserRole.SUPER_ADMIN
        self.submit_order_button.setEnabled(order is not None and order.status == "DRAFT")
        self.approve_order_button.setEnabled(admin and order is not None and order.status == "PENDING_APPROVAL")
        self.receive_button.setEnabled(order is not None and order.status in ("APPROVED", "CONFIRMED") and bool(self.order_items))

    def _order_selected(self) -> None:
        order = self._selected_order()
        self.order_item_table.clearContents()
        self.order_items = []
        if order is not None:
            self.order_items = self.service.order_items(order.id)
            self.order_item_table.setRowCount(len(self.order_items))
            for row, item in enumerate(self.order_items):
                remaining = item.ordered_quantity - item.received_quantity
                values = (
                    item.item_code, item.item_name, str(item.ordered_quantity),
                    str(item.received_quantity), str(remaining), f"₱{item.unit_cost:,.2f}",
                )
                self._fill_row(self.order_item_table, row, values, item.id)
            self.order_item_table.resizeColumnsToContents()
        else:
            self.order_item_table.setRowCount(0)
        self._update_order_actions()

    def _create_request(self) -> None:
        dialog = PurchaseRequestDialog(self, self.inventory_repository)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            item_id, quantity, estimated_unit_cost, notes = dialog.values()
            self.service.create_request(
                item_id, quantity, estimated_unit_cost, self.user, notes
            )
        except Exception as error:
            self._show_error(error)
            return
        self.refresh_requests()

    def _submit_request(self) -> None:
        request = self._selected_request()
        if request is None:
            return
        try:
            self.service.submit_request(request.id, self.user)
        except Exception as error:
            self._show_error(error)
            return
        self.refresh_requests()

    def _approve_request(self) -> None:
        request = self._selected_request()
        if request is None:
            return
        try:
            self.service.approve_request(request.id, self.user)
        except Exception as error:
            self._show_error(error)
            return
        self.refresh_requests()

    def _reject_request(self) -> None:
        request = self._selected_request()
        if request is None:
            return
        reason, accepted = self._text_prompt("Reject Purchase Request", "Reason")
        if not accepted:
            return
        try:
            self.service.reject_request(request.id, self.user, reason)
        except Exception as error:
            self._show_error(error)
            return
        self.refresh_requests()

    def _convert_request(self) -> None:
        request = self._selected_request()
        if request is None:
            return
        dialog = ConvertToPoDialog(self, self.supplier_service)
        if dialog.supplier_combo.count() == 0:
            self._show_error(ValueError("Add an active supplier before creating a purchase order"))
            return
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            supplier_id, delivery_date, notes = dialog.values()
            self.service.convert_request_to_po(
                request.id, supplier_id, self.user, delivery_date, notes
            )
        except Exception as error:
            self._show_error(error)
            return
        self.refresh_requests()
        self.refresh_orders()

    def _submit_order(self) -> None:
        order = self._selected_order()
        if order is None:
            return
        try:
            self.service.submit_order(order.id, self.user)
        except Exception as error:
            self._show_error(error)
            return
        self.refresh_orders()

    def _approve_order(self) -> None:
        order = self._selected_order()
        if order is None:
            return
        try:
            self.service.approve_order(order.id, self.user)
        except Exception as error:
            self._show_error(error)
            return
        self.refresh_orders()

    def _receive_item(self) -> None:
        row = self.order_item_table.currentRow()
        if row < 0 or row >= len(self.order_items):
            self._show_error(ValueError("Select a PO item to receive"))
            return
        item = self.order_items[row]
        if item.received_quantity >= item.ordered_quantity:
            self._show_error(ValueError("This item has already been fully received"))
            return
        dialog = ReceiveItemDialog(item, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            quantity, remarks = dialog.values()
            order = self.service.receive_item(item.id, quantity, self.user, remarks)
        except Exception as error:
            self._show_error(error)
            return
        self.refresh_orders()
        for row_index, listed_order in enumerate(self.orders):
            if listed_order.id == order.id:
                self.order_table.selectRow(row_index)
                break

    @staticmethod
    def _text_prompt(title: str, label: str) -> tuple[str, bool]:
        dialog = QDialog()
        dialog.setWindowTitle(title)
        layout = QVBoxLayout(dialog)
        edit = LineEdit(dialog)
        edit.setPlaceholderText(label)
        layout.addWidget(edit)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=dialog,
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        return edit.text(), accepted

    @staticmethod
    def _show_error(error: Exception) -> None:
        QMessageBox.warning(None, "Purchase Order Operation", str(error))
