"""Purchase request, approval, PO and receiving business workflows."""

from __future__ import annotations

from models.purchase_order import PurchaseOrder, PurchaseOrderItem, PurchaseRequest
from models.user import User, UserRole
from repositories.purchase_order_repo import PurchaseOrderRepository


class PurchaseOrderService:
    """Enforces procurement transitions and role rules."""

    def __init__(self, repository: PurchaseOrderRepository | None = None) -> None:
        self.repository = repository or PurchaseOrderRepository()

    def list_requests(self, status: str = "ALL") -> list[PurchaseRequest]:
        return self.repository.list_purchase_requests(status)

    def request_items(self, request_id: int) -> list[tuple[int, str, str, int, float]]:
        return self.repository.get_purchase_request_items(request_id)

    def create_request(self, item_id: int, quantity: int, estimated_unit_cost: float, user: User, notes: str) -> PurchaseRequest:
        self._require_staff_or_admin(user)
        if quantity <= 0:
            raise ValueError("Requested quantity must be greater than zero")
        if estimated_unit_cost < 0:
            raise ValueError("Estimated unit cost cannot be negative")
        return self.repository.create_purchase_request(item_id, quantity, estimated_unit_cost, user.id, notes.strip() or None)

    def submit_request(self, request_id: int, user: User) -> None:
        self._require_staff_or_admin(user)
        self.repository.submit_purchase_request(request_id, user.id)

    def approve_request(self, request_id: int, user: User) -> None:
        self._require_admin(user)
        self.repository.approve_purchase_request(request_id, user.id)

    def reject_request(self, request_id: int, user: User, reason: str) -> None:
        self._require_admin(user)
        if not reason.strip():
            raise ValueError("Rejection reason is required")
        self.repository.reject_purchase_request(request_id, user.id, reason.strip())

    def list_orders(self, status: str = "ALL") -> list[PurchaseOrder]:
        return self.repository.list_purchase_orders(status)

    def order_items(self, purchase_order_id: int) -> list[PurchaseOrderItem]:
        return self.repository.get_purchase_order_items(purchase_order_id)

    def convert_request_to_po(
        self,
        request_id: int,
        supplier_id: int,
        user: User,
        expected_delivery_date: str | None,
        notes: str,
    ) -> PurchaseOrder:
        self._require_admin(user)
        return self.repository.convert_request_to_po(
            request_id, supplier_id, user.id, expected_delivery_date, notes.strip() or None
        )

    def submit_order(self, purchase_order_id: int, user: User) -> None:
        self._require_staff_or_admin(user)
        self.repository.submit_purchase_order(purchase_order_id, user.id)

    def approve_order(self, purchase_order_id: int, user: User) -> None:
        self._require_admin(user)
        self.repository.approve_purchase_order(purchase_order_id, user.id)

    def receive_item(self, po_item_id: int, quantity: int, user: User, remarks: str) -> PurchaseOrder:
        self._require_staff_or_admin(user)
        if quantity <= 0:
            raise ValueError("Received quantity must be greater than zero")
        return self.repository.receive_item(po_item_id, quantity, user.id, remarks.strip() or None)

    @staticmethod
    def _require_admin(user: User) -> None:
        if user.role != UserRole.SUPER_ADMIN:
            raise PermissionError("Only a Super Admin can approve procurement records")

    @staticmethod
    def _require_staff_or_admin(user: User) -> None:
        if user.role not in (UserRole.SUPER_ADMIN, UserRole.INVENTORY_STAFF):
            raise PermissionError("You are not authorized for procurement operations")
