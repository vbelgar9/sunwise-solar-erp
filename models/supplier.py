"""Supplier domain models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Supplier:
    id: int
    supplier_code: str
    supplier_name: str
    contact_person: str | None
    phone: str | None
    email: str | None
    address: str | None
    tax_id: str | None
    is_active: bool


@dataclass(frozen=True, slots=True)
class SupplierPurchase:
    purchase_order_id: int
    po_number: str
    order_date: str
    status: str
    total_amount: float
    item_count: int

