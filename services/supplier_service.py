"""Supplier management use cases."""

from __future__ import annotations

from models.supplier import Supplier, SupplierPurchase
from repositories.supplier_repo import SupplierRepository


class SupplierService:
    """Validates supplier master data before calling the repository."""

    def __init__(self, repository: SupplierRepository | None = None) -> None:
        self.repository = repository or SupplierRepository()

    def list_suppliers(self, search: str = "", active_only: bool = True) -> list[Supplier]:
        return self.repository.list_suppliers(search, active_only)

    def purchase_history(self, supplier_id: int) -> list[SupplierPurchase]:
        return self.repository.purchase_history(supplier_id)

    def add_supplier(
        self,
        supplier_code: str,
        supplier_name: str,
        contact_person: str,
        phone: str,
        email: str,
        address: str,
        tax_id: str,
    ) -> Supplier:
        self._validate(supplier_code, supplier_name)
        return self.repository.create_supplier(
            supplier_code.strip().upper(),
            supplier_name.strip(),
            contact_person.strip() or None,
            phone.strip() or None,
            email.strip() or None,
            address.strip() or None,
            tax_id.strip() or None,
        )

    def edit_supplier(
        self,
        supplier_id: int,
        supplier_code: str,
        supplier_name: str,
        contact_person: str,
        phone: str,
        email: str,
        address: str,
        tax_id: str,
    ) -> Supplier:
        self._validate(supplier_code, supplier_name)
        return self.repository.update_supplier(
            supplier_id,
            supplier_code.strip().upper(),
            supplier_name.strip(),
            contact_person.strip() or None,
            phone.strip() or None,
            email.strip() or None,
            address.strip() or None,
            tax_id.strip() or None,
        )

    def archive_supplier(self, supplier_id: int) -> None:
        self.repository.archive_supplier(supplier_id)

    @staticmethod
    def _validate(supplier_code: str, supplier_name: str) -> None:
        if not supplier_code.strip():
            raise ValueError("Supplier code is required")
        if not supplier_name.strip():
            raise ValueError("Supplier name is required")
