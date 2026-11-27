"""Domain models for project material reservations and documents."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AllocationItem:
    id: int
    allocation_id: int
    item_id: int
    item_code: str
    item_name: str
    unit_of_measure: str
    requested_quantity: int
    unit_price: float
    reserved_quantity: int
    issued_quantity: int

    @property
    def amount(self) -> float:
        return self.requested_quantity * self.unit_price


@dataclass(frozen=True, slots=True)
class ProjectAllocation:
    id: int
    allocation_number: str
    project_id: int
    project_code: str
    project_name: str
    customer_name: str
    status: str
    allocation_date: str
    notes: str | None
    item_count: int
    total_amount: float


@dataclass(frozen=True, slots=True)
class Project:
    id: int
    project_code: str
    project_name: str
    customer_name: str


@dataclass(frozen=True, slots=True)
class QuotationReceipt:
    id: int
    allocation_id: int
    document_type: str
    document_number: str
    document_date: str
    amount: float
    pdf_path: str | None = None
