"""Purchase request and purchase order domain models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PurchaseRequest:
    id: int
    request_number: str
    status: str
    requested_by: int
    requester_name: str
    approved_by: int | None
    notes: str | None
    created_at: str
    item_count: int
    total_estimated: float


@dataclass(frozen=True, slots=True)
class PurchaseOrder:
    id: int
    po_number: str
    purchase_request_id: int | None
    purchase_request_number: str | None
    supplier_id: int
    supplier_name: str
    status: str
    order_date: str
    total_amount: float
    created_by: int
    approved_by: int | None
    confirmed_by: int | None
    item_count: int
    received_lines: int


@dataclass(frozen=True, slots=True)
class PurchaseOrderItem:
    id: int
    purchase_order_id: int
    item_id: int
    item_code: str
    item_name: str
    ordered_quantity: int
    received_quantity: int
    unit_cost: float

