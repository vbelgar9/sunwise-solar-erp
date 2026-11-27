"""Inventory domain models and filter types."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class InventoryItem:
    id: int
    item_code: str
    item_name: str
    description: str | None
    category_id: int | None
    category_name: str | None
    unit_of_measure: str
    physical_stock: int
    reserved_stock: int
    available_stock: int
    reorder_level: int
    is_active: bool


@dataclass(frozen=True, slots=True)
class InventoryFilters:
    search: str = ""
    category_id: int | None = None
    stock_status: str = "ALL"
    active_only: bool = True


@dataclass(frozen=True, slots=True)
class StockOutRequest:
    id: int
    request_number: str
    status: str
    item_id: int
    item_name: str
    requested_quantity: int
    reserved_quantity: int
    requested_by: int
    created_at: str

