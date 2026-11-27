"""Inventory business rules and application use cases."""

from __future__ import annotations

from repositories.inventory_repo import InventoryRepository
from models.inventory import InventoryFilters, InventoryItem, StockOutRequest


class InventoryService:
    """Validates inventory operations before delegating to the repository."""

    def __init__(self, repository: InventoryRepository | None = None) -> None:
        self.repository = repository or InventoryRepository()

    def list_items(self, filters: InventoryFilters | None = None) -> list[InventoryItem]:
        return self.repository.list_items(filters or InventoryFilters())

    def categories(self) -> list[tuple[int, str]]:
        return self.repository.get_categories()

    def add_item(
        self,
        item_code: str,
        item_name: str,
        description: str,
        category_id: int | None,
        unit_of_measure: str,
        reorder_level: int,
    ) -> InventoryItem:
        self._validate_master_fields(item_code, item_name, unit_of_measure, reorder_level)
        return self.repository.create_item(
            item_code.strip().upper(), item_name.strip(), description.strip() or None,
            category_id, unit_of_measure.strip().upper(), reorder_level,
        )

    def edit_item(
        self,
        item_id: int,
        item_code: str,
        item_name: str,
        description: str,
        category_id: int | None,
        unit_of_measure: str,
        reorder_level: int,
    ) -> InventoryItem:
        self._validate_master_fields(item_code, item_name, unit_of_measure, reorder_level)
        return self.repository.update_item(
            item_id, item_code.strip().upper(), item_name.strip(), description.strip() or None,
            category_id, unit_of_measure.strip().upper(), reorder_level,
        )

    def archive_item(self, item_id: int) -> None:
        self.repository.archive_item(item_id)

    def stock_in(self, item_id: int, quantity: int, user_id: int, remarks: str) -> InventoryItem:
        if quantity <= 0:
            raise ValueError("Stock In quantity must be greater than zero")
        return self.repository.stock_in(item_id, quantity, user_id, remarks.strip() or None)

    def request_stock_out(
        self,
        item_id: int,
        quantity: int,
        user_id: int,
        notes: str,
    ) -> StockOutRequest:
        return self.repository.create_stock_out_request(item_id, quantity, user_id, notes.strip() or None)

    def adjust_stock(self, item_id: int, physical_delta: int, user_id: int, remarks: str) -> InventoryItem:
        if physical_delta == 0:
            raise ValueError("Adjustment quantity cannot be zero")
        if not remarks.strip():
            raise ValueError("An adjustment reason is required")
        return self.repository.adjust_stock(item_id, physical_delta, user_id, remarks.strip())

    @staticmethod
    def _validate_master_fields(
        item_code: str,
        item_name: str,
        unit_of_measure: str,
        reorder_level: int,
    ) -> None:
        if not item_code.strip():
            raise ValueError("Item code is required")
        if not item_name.strip():
            raise ValueError("Item name is required")
        if not unit_of_measure.strip():
            raise ValueError("Unit of measure is required")
        if reorder_level < 0:
            raise ValueError("Reorder level cannot be negative")
